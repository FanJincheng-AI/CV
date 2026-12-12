"""Checkout-local tests and synthetic rounds; no SSH, provider or device use."""
import ast
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / 'verification/runs' / uuid.uuid4().hex
ENV = dict(os.environ, PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1')
for name in ('CV_MODEL_API_KEY', 'OPENAI_API_KEY', 'PYTHONPATH', 'PYTHONHOME'):
    ENV.pop(name, None)


def command(label, arguments, timeout=240):
    reply = subprocess.run(list(map(str, arguments)), cwd=ROOT, env=ENV,
                           capture_output=True, timeout=timeout)
    (RUN / (label + '.stdout.txt')).write_bytes(reply.stdout)
    (RUN / (label + '.stderr.txt')).write_bytes(reply.stderr)
    if reply.returncode:
        raise RuntimeError(f'{label} failed; see {RUN}')
    return reply.stdout.decode('utf-8-sig')


def main():
    RUN.mkdir(parents=True)
    result = {'ok': False, 'run': str(RUN), 'ssh_connected': False,
              'hardware_executed': False, 'provider_called': False}
    try:
        syntax_count = 0
        for directory in ('cv_workbench', 'cv_closed_loop', 'cv_machine', 'scripts', 'verification'):
            for folder, children, files in os.walk(ROOT / directory):
                children[:] = [name for name in children if name not in
                               {'.venv', '__pycache__', 'workspaces', 'runs', 'bin', 'obj'}]
                for name in files:
                    if not name.endswith('.py'):
                        continue
                    path = Path(folder) / name
                    ast.parse(path.read_text('utf-8-sig'), filename=str(path))
                    syntax_count += 1
        result['python_syntax'] = syntax_count
        (RUN / 'python-syntax.stdout.txt').write_text(f'{syntax_count} Python modules parsed\n', 'utf-8')
        result['package_info'] = json.loads(command('package-info', [sys.executable, '-B', ROOT / 'cv_machine/deploy.py', '--package-info']))
        # .NET Framework ZIP extraction still has a 260-character path limit.
        # Keep installer fixtures out of deeply nested checkout/report paths.
        with tempfile.TemporaryDirectory(prefix='cv-tests-') as scratch:
            scratch_path = Path(scratch).resolve()
            if scratch_path.parent != Path(tempfile.gettempdir()).resolve():
                raise RuntimeError('Unexpected test temporary directory')
            command('deployment-tests', [sys.executable, '-B', '-m', 'pytest', 'cv_machine/tests', '-q',
                                       '--tb=short', '--basetemp', scratch_path / 'pytest',
                                       '--junitxml', RUN / 'deployment-tests.xml'])
        suite = ET.parse(RUN / 'deployment-tests.xml').find('testsuite')
        result['deployment_tests'] = {key: int(suite.get(key, '0')) for key in ('tests','failures','errors','skipped')}
        workspace = RUN / 'synthetic-workspace'
        command('init-simulator', [sys.executable, '-B', ROOT / 'cv_workbench/run.py', 'init', workspace])
        try:
            rounds = json.loads(command('two-rounds', [sys.executable, '-B', ROOT / 'cv_workbench/run.py',
                                                    '--workspace', workspace / 'workspace.json', 'demo'], timeout=120))
            if not rounds['ok'] or len(rounds['rounds']) != 2:
                raise RuntimeError('Synthetic demo did not finish two rounds')
            result['two_rounds'] = [row['execution_state'] for row in rounds['rounds']]
        finally:
            command('stop-simulator', [sys.executable, '-B', ROOT / 'cv_workbench/run.py',
                                       '--workspace', workspace / 'workspace.json', 'simulator-stop'])
        result['ok'] = True
    except Exception as error:
        result['error'] = str(error)
    target = ROOT / 'verification/latest-result.json'
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', 'utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
