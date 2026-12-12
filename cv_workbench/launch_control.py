"""One writable Pi session per target on this Windows host, across entrypoints."""
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
import ctypes,json,os,threading
from .errors import WorkbenchError

_active={};_gate=threading.RLock()

def target_key(workspace):
 m=workspace.machine;t=m.get('transport',{})
 if m.get('kind')=='rpc':
  if not str(m.get('machine_id','')).strip():raise WorkbenchError('LAUNCH_IDENTITY_MISSING','设备身份缺失，未启动Agent')
  target=['device',str(m['machine_id']).strip().casefold()]
 else:target=['simulated',str(workspace.config_path.resolve()).casefold()]
 return sha256(json.dumps(target,ensure_ascii=True).encode()).hexdigest()

@contextmanager
def agent_lease(workspace):
 key=target_key(workspace);identity=(threading.get_ident(),key);handle=None
 with _gate:
  if identity in _active:_active[identity][1]+=1
  else:
   if os.name!='nt':raise WorkbenchError('LAUNCH_GUARD_UNAVAILABLE','当前会话互斥仅支持Windows，未启动Agent')
   k=ctypes.WinDLL('kernel32',use_last_error=True)
   k.CreateMutexW.argtypes=[ctypes.c_void_p,ctypes.c_bool,ctypes.c_wchar_p];k.CreateMutexW.restype=ctypes.c_void_p
   k.WaitForSingleObject.argtypes=[ctypes.c_void_p,ctypes.c_uint32];k.WaitForSingleObject.restype=ctypes.c_uint32
   k.ReleaseMutex.argtypes=[ctypes.c_void_p];k.CloseHandle.argtypes=[ctypes.c_void_p]
   handle=k.CreateMutexW(None,False,'Global\\CVRemote.PiSession.'+key)
   if not handle:raise WorkbenchError('LAUNCH_GUARD_UNAVAILABLE','无法核对Agent会话占用；未创建第二会话')
   wait=k.WaitForSingleObject(handle,0)
   if wait not in (0,0x80):
    k.CloseHandle(handle)
    if wait!=0x102:raise WorkbenchError('LAUNCH_GUARD_UNAVAILABLE','无法可靠核对Agent占用，未创建第二会话')
    raise WorkbenchError('AGENT_ALREADY_RUNNING','该设备已有Agent会话，请使用原窗口；未读取模型凭据或创建第二会话')
   _active[identity]=[handle,1,k]
 try:yield
 finally:
  with _gate:
   item=_active[identity];item[1]-=1
   if item[1]==0:
    del _active[identity];item[2].ReleaseMutex(item[0]);item[2].CloseHandle(item[0])
