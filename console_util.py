"""Safe console output so optional-import warnings work on all Windows code pages."""


def boot_print(msg: str) -> None:
    try:
        print(msg)
    except UnicodeEncodeError:
        print(msg.encode("ascii", "replace").decode("ascii"))
