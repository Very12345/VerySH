"""One PTY check for the POSIX frontend of the shared REPL."""
import argparse,os,pty,re,select,subprocess,time
from pathlib import Path
ap=argparse.ArgumentParser();ap.add_argument('--host',type=Path,required=True);args=ap.parse_args();host=args.host.resolve()
master,slave=pty.openpty();env=dict(os.environ,VERYSH_REPL_HISTORY='-',VERYSH_LIBRARY_DIR=str(host.parent/'lib'))
child=subprocess.Popen([str(host),'--repl'],stdin=slave,stdout=slave,stderr=slave,env=env);os.close(slave)
def receive(predicate):
    data=b'';deadline=time.monotonic()+10
    while time.monotonic()<deadline:
        if select.select([master],[],[],.2)[0]:data+=os.read(master,16384)
        if predicate(data):return data
    raise AssertionError(repr(data[-1000:]))
try:
    receive(lambda s:b':help' in s)
    os.write(master,b'Var Int UniqueName 8\r')
    receive(lambda s:s.endswith(b'vsh> ') or s.endswith(b'>>> '))
    os.write(master,b'+ UniqueN\t 1\r')
    receive(lambda s:re.search(rb'\n9\r*\n',s) is not None)
    os.write(master,b'\x1b[A\r')
    # Wait for the next prompt: the editor leaves raw mode while a line runs, so an early Ctrl-D is consumed by the canonical tty.
    receive(lambda s:re.search(rb'\n9\r*\n',s) is not None and s.endswith(b'>>> '))
    os.write(master,b'\x04');child.wait(timeout=5);assert child.returncode==0
    print('POSIX shared REPL: Tab completes a declared variable; Up recalls and reruns the expression; Ctrl-D exits.')
finally:
    if child.poll() is None:child.kill();child.wait()
    os.close(master)
