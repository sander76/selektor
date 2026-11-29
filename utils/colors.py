import curses
from itertools import batched
cols=6

testcolor=196
def c_main(scr: curses.window) -> int:
    curses.start_color()
    rows, _ = scr.getmaxyx()
    
    cur_row=1

    for btch in batched(range(1,min(curses.COLORS,curses.COLOR_PAIRS)),cols):
        cur_col=1
        if cur_row+1 >= rows:
            break

        for clr in btch:
            curses.init_pair(clr,curses.COLOR_BLACK,clr)
            scr.addstr(cur_row,cur_col,f"bg color: {clr:<2}",curses.color_pair(clr))
            cur_col+=15
        cur_row+=1
    curses.init_pair(1,curses.COLOR_BLACK,testcolor)
    scr.addstr(cur_row+1,0,f"testcolor {testcolor}",curses.color_pair(1))

    scr.refresh()
    scr.getch()  # press any key to exit
    return 0


def main() -> int:
    return curses.wrapper(c_main)


if __name__ == "__main__":
    exit(main())
