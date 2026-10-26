import curses

def c_main(scr:curses.window):
    def foreground():
        for i in range(256):
            curses.init_pair(i,curses.COLOR_BLACK,i)

    while True:
        for i in range(256):
           scr.addstr(0,i,f"fg color: {i}",curses.color_pair(i))


def main()->int:
    return curses.wrapper(c_main)

if __name__=="__main__":
    exit(main())
