from series import *
import psutil
if __name__=='__main__':
    todo=sys.argv[1:] or ['compat750','rated','compat750_resume','rated_resume','stress_low750','stress_high750']
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
        active=[]
        while active or todo:
            for f in active.copy():
                if f.done():f.result();active.remove(f)
            free=psutil.virtual_memory().available/2**20
            if todo and len(active)<3 and free> (1520 if not active else 1710 if len(active)==1 else 1930):
                active.append(ex.submit(go,'A',todo.pop(0)))
                time.sleep(35)
            elif active or todo:time.sleep(10)

