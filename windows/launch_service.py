"""把服务启动到调用方进程树之外。

为什么需要：如果服务作为某个会话（终端/IDE/自动化工具）的子进程启动，宿主退出或
空闲清理时可能连带终止整棵进程树，表现为"服务无故消失、日志没有任何记录"。
CREATE_BREAKAWAY_FROM_JOB 让子进程脱离作业对象，从而独立存活。

用法：python launch_service.py
"""
import os
import subprocess
import sys

DIR = os.path.dirname(os.path.abspath(__file__))
BAT = os.path.join(DIR, "start_service.bat")

CREATE_BREAKAWAY_FROM_JOB = 0x01000000
CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_PROCESS_GROUP = 0x00000200


def main():
    if not os.path.isfile(BAT):
        print("缺少 start_service.bat：%s" % BAT)
        return 1

    modes = [
        ("breakaway+newgroup",
         CREATE_BREAKAWAY_FROM_JOB | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW),
        ("breakaway only", CREATE_BREAKAWAY_FROM_JOB | CREATE_NO_WINDOW),
        ("plain", CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW),
    ]
    for label, flags in modes:
        try:
            p = subprocess.Popen(["cmd", "/c", BAT], cwd=DIR, close_fds=True,
                                 creationflags=flags,
                                 stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
        except OSError as e:
            print("FAIL mode=%s -> %s (winerror=%s)"
                  % (label, e, getattr(e, "winerror", None)))
            continue
        print("OK   mode=%s pid=%s" % (label, p.pid))
        return 0
    print("所有模式均失败")
    return 2


if __name__ == "__main__":
    sys.exit(main())
