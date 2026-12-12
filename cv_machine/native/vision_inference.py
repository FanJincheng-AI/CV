#!/usr/bin/env python3
import argparse
import json
import sys
from pathlib import Path


def softmax(values):
    import numpy as np
    values = values - np.max(values)
    exp_values = np.exp(values)
    return exp_values / np.sum(exp_values)


def center_square_crop(image):
    """Match the center-square preprocessing used during model training."""
    width, height = image.size
    side = min(width, height)
    left = (width - side) // 2
    top = (height - side) // 2
    return image.crop((left, top, left + side, top + side))


def robust_grayscale_normalize(image, settings):
    """Apply the grayscale percentile normalization declared by training metadata."""
    import numpy as np
    from PIL import Image

    if settings.get("method") != "percentile_range":
        raise RuntimeError(
            "不支持模型声明的亮度归一化方法："
            f"{settings.get('method')}"
        )
    lower = float(settings.get("lower_percentile", 2.0))
    upper = float(settings.get("upper_percentile", 98.0))
    minimum_span = float(settings.get("minimum_span", 24.0))
    output_low = float(settings.get("output_low", 0.05))
    output_high = float(settings.get("output_high", 0.95))
    if not 0.0 <= lower < upper <= 100.0:
        raise RuntimeError("模型元数据中的灰度百分位参数无效")
    if minimum_span <= 0.0 or not 0.0 <= output_low < output_high <= 1.0:
        raise RuntimeError("模型元数据中的灰度归一化范围无效")

    pixels = np.asarray(image.convert("L"), dtype=np.float32)
    low, high = np.percentile(pixels, [lower, upper])
    midpoint = (float(low) + float(high)) / 2.0
    span = max(float(high - low), minimum_span)
    normalized = np.clip(0.5 + (pixels - midpoint) / span, 0.0, 1.0)
    normalized = output_low + normalized * (output_high - output_low)
    grayscale = Image.fromarray(
        np.rint(normalized * 255.0).astype(np.uint8), mode="L"
    )
    return grayscale.convert("RGB")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--labels", required=True)
    parser.add_argument(
        "--metadata",
        help="模型元数据 JSON；默认读取 ONNX 同目录的 model_metadata.json",
    )
    parser.add_argument(
        "--size",
        type=int,
        help="覆盖元数据中的输入尺寸；未提供元数据时默认 224",
    )
    args = parser.parse_args()

    import numpy as np
    import onnxruntime as ort
    from PIL import Image

    with open(args.labels, "r", encoding="utf-8") as handle:
        labels = [line.strip().upper() for line in handle if line.strip()]
    if not labels:
        raise RuntimeError("标签文件为空")

    metadata_path = (
        Path(args.metadata)
        if args.metadata
        else Path(args.model).with_name("model_metadata.json")
    )
    metadata = {}
    if metadata_path.exists():
        with metadata_path.open("r", encoding="utf-8") as handle:
            metadata = json.load(handle)
        crop_rule = metadata.get("preprocessing", {}).get("crop")
        if crop_rule and crop_rule != "largest_center_square":
            raise RuntimeError(f"不支持模型声明的裁剪规则：{crop_rule}")

    image_size = args.size or int(metadata.get("image_size", 224))
    mean = np.asarray(
        metadata.get("normalization_mean", [0.485, 0.456, 0.406]),
        dtype=np.float32,
    )
    std = np.asarray(
        metadata.get("normalization_std", [0.229, 0.224, 0.225]),
        dtype=np.float32,
    )

    with Image.open(args.image) as source_image:
        image = center_square_crop(source_image)
        preprocessing = metadata.get("preprocessing", {})
        intensity_settings = preprocessing.get("intensity_normalization")
        if intensity_settings:
            operation_order = preprocessing.get("operation_order")
            expected_order = [
                "crop", "resize", "grayscale", "intensity_normalization",
                "channel_replication", "imagenet_normalization",
            ]
            if operation_order != expected_order:
                raise RuntimeError(
                    "模型元数据中的预处理顺序不受支持，请使用与该模型配套的推理脚本"
                )
            grayscale_method = preprocessing.get("grayscale")
            if grayscale_method != "pil_luminance":
                raise RuntimeError(
                    f"不支持模型声明的灰度方法：{grayscale_method}"
                )
            if preprocessing.get("channel_replication") != 3:
                raise RuntimeError("模型要求的灰度通道复制数不是3")
            image = image.resize((image_size, image_size), Image.BILINEAR)
            image = robust_grayscale_normalize(image, intensity_settings)
        else:
            # Preserve compatibility with older RGB models and metadata.
            image = image.convert("RGB").resize(
                (image_size, image_size), Image.BILINEAR
            )
    tensor = np.asarray(image, dtype=np.float32) / 255.0
    tensor = (tensor - mean) / std
    tensor = np.transpose(tensor, (2, 0, 1))[None, ...].astype(np.float32)

    session = ort.InferenceSession(args.model, providers=["CPUExecutionProvider"])
    model_input = session.get_inputs()[0]
    input_name = model_input.name
    input_shape = model_input.shape
    if (
        len(input_shape) == 4
        and isinstance(input_shape[2], int)
        and isinstance(input_shape[3], int)
        and (input_shape[2] != image_size or input_shape[3] != image_size)
    ):
        raise RuntimeError(
            f"推理尺寸 {image_size} 与 ONNX 输入尺寸 "
            f"{input_shape[2]}x{input_shape[3]} 不一致"
        )
    output = session.run(None, {input_name: tensor})[0]
    scores = np.asarray(output).reshape(-1)
    if scores.size != len(labels):
        raise RuntimeError(
            f"模型输出类别数 {scores.size} 与标签数量 {len(labels)} 不一致"
        )
    probabilities = softmax(scores)
    index = int(np.argmax(probabilities))

    print(
        json.dumps(
            {
                "label": labels[index],
                "confidence": float(probabilities[index]),
                "class_index": index,
                "probabilities": {
                    label: float(probabilities[i])
                    for i, label in enumerate(labels)
                },
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
