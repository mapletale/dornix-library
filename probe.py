import sys,os,pty,time,select,fcntl,termios,struct
if len(sys.argv)>1:
    import curses
    def m(s):
        curses.mousemask(curses.ALL_MOUSE_EVENTS|curses.REPORT_MOUSE_POSITION); curses.mouseinterval(0); s.keypad(True)
        out=[]
        while True:
            c=s.getch()
            if c==ord('q'): break
            try: out.append((c, curses.getmouse()[1:3], hex(curses.getmouse()[4])) if False else (c,)+curses.getmouse())
            except curses.error: out.append((c,'err'))
        open(sys.argv[1],'w').write(repr([hasattr(curses,'BUTTON5_PRESSED'),hex(curses.REPORT_MOUSE_POSITION),hex(curses.BUTTON4_PRESSED)]+[ (o[0],)+tuple(o[1:-1])+(hex(o[-1]),) if len(o)>2 else o for o in out]))
    curses.wrapper(m); sys.exit()
import curses
curses.setupterm("xterm-256color"); k=curses.tigetstr("kmous"); print(sys.version, k, getattr(curses,'ncurses_version',None))
pid,fd=pty.fork()
if pid==0:
    os.environ['TERM']='xterm-256color'; os.execv(sys.executable,[sys.executable,__file__,'/tmp/out.txt'])
fcntl.ioctl(fd,termios.TIOCSWINSZ,struct.pack("HHHH",36,150,0,0))
def pump(t):
    e=time.time()+t
    while time.time()<e:
        if select.select([fd],[],[],.05)[0]:
            try: os.read(fd,9999)
            except OSError: return
pump(1.5)
def ev(b,x,y,up=False):
    if k==b"\x1b[<": return ("\x1b[<%d;%d;%d%s"%(b,x+1,y+1,"m" if up else "M")).encode()
    return b"\x1b[M"+bytes([32+(3 if up else b),33+x,33+y])
for e in (ev(0,5,5),ev(0,5,5,True),ev(64,5,5),ev(65,5,5),ev(65,110,5),ev(32,6,5)): os.write(fd,e); pump(.3)
os.write(fd,b'q'); pump(1); print(open('/tmp/out.txt').read())
