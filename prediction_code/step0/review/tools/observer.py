"""Test instrumentation only. Installed into a dedicated test runtime as sitecustomize."""
import sys,os,atexit,time,json
def activate():
 port=os.environ['P0_BASE'];log=os.environ['P0_LOG']
 def norm(x):return os.path.normcase(os.path.abspath(os.fsdecode(x)))
 base=norm(port);system=norm(os.environ['SystemRoot']);root=norm(os.environ['P0_ROOT'])
 def token(p):
  t=norm(p)
  for h,n in [(root,'ROOT'),(base,'PORT'),(system,'OS')]:
   if t==h or t.startswith(h+os.sep):return n+os.path.abspath(os.fsdecode(p))[len(h):].replace('\\','/')
  return 'EXTERNAL/'+os.path.basename(t)
 names=set();blocked=[];denied=[];subs=[];net=[];libs=set()
 file=os.path.join(log,str(os.getpid())+'.json');start=time.time()
 def hook(e,a):
  if e=='open' and isinstance(a[0],(str,bytes)):
   p=a[0]
   if p in (os.devnull,'nul','NUL','<stdin>','<stdout>','<stderr>'):return
   x=token(p)
   if x.startswith('EXTERNAL/'):
    denied.append([e,x]);raise PermissionError('outside isolated test root: '+x)
   if not x.endswith(('.pyc','.pyo')): names.add(x)
  elif e in ('socket.connect','socket.bind','socket.sendto','socket.getaddrinfo','socket.gethostbyname','socket.gethostbyaddr','socket.getnameinfo','socket.sendmsg'):
   net.append(e);raise PermissionError('network disabled for phase 0')
  elif e=='subprocess.Popen':
   x=token(a[0])
   if norm(a[0])!=norm(sys.executable):blocked.append(x);raise PermissionError('non-runtime subprocess')
   subs.append(x)
  elif e=='ctypes.dlopen' and a[0] is not None:
   z=os.fsdecode(a[0])
   if os.path.isabs(z):
    z=token(z)
    if z.startswith('EXTERNAL/'):denied.append([e,z]);raise PermissionError(z)
   libs.add(z)
 def finish():
  native=[]
  if 'psutil' in sys.modules:
   try:
    import ctypes as ct
    lib=ct.windll.kernel32
    arr=(ct.c_void_p*4096)();size=ct.c_ulong()
    assert lib.K32EnumProcessModules(ct.c_void_p(-1),arr,ct.sizeof(arr),ct.byref(size))
    buf=ct.create_unicode_buffer(32768)
    assert size.value < ct.sizeof(arr)
    for j in range(size.value//ct.sizeof(ct.c_void_p)):
     assert lib.GetModuleFileNameW(ct.c_void_p(arr[j]),buf,len(buf))
     native.append(token(buf.value))
    native=sorted(set(native))
   except Exception as ex:native=['unavailable '+type(ex).__name__]
  mods={k:token(m.__file__) for k,m in list(sys.modules.items()) if getattr(m,'__file__',None) and not str(m.__file__).startswith('<')}
  r=dict(start=start,end=time.time(),pid=os.getpid(),parent=os.getppid(),cwd=token(os.getcwd()),exe=token(sys.executable),python=sys.version,sys_path=list(map(token,sys.path)),denied=denied,network=net,children=subs,blocked_processes=blocked,opened=sorted(names),modules=mods,ctypes=sorted(libs),native=native)
  with open(file,'w',encoding='utf8') as f:json.dump(r,f,ensure_ascii=False)
 sys.addaudithook(hook)
 atexit.register(finish)
if 'P0_LOG' in os.environ:activate()


