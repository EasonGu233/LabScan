def copy_windows(hwnd,text):
    import ctypes as c
    from ctypes import wintypes as wt
    user,kernel=c.windll.user32,c.windll.kernel32
    ptr=c.c_void_p
    for fn,params,result in (
        (user.OpenClipboard,[wt.HWND],wt.BOOL),
        (user.RegisterClipboardFormatW,[wt.LPCWSTR],wt.UINT),
        (user.SetClipboardData,[wt.UINT,ptr],ptr),
        (kernel.GlobalAlloc,[wt.UINT,c.c_size_t],ptr),
        (kernel.GlobalLock,[ptr],ptr),(kernel.GlobalUnlock,[ptr],wt.BOOL),
        (kernel.GlobalFree,[ptr],ptr)):
        fn.argtypes=params
        fn.restype=result
    formats=["CanIncludeInClipboardHistory","CanUploadToCloudClipboard"]
    items=[(user.RegisterClipboardFormatW(f),bytes(4)) for f in formats]
    items.append((13,(text+"\0").encode("utf-16le")))
    if not hwnd or not all(f for f,_ in items) or not user.OpenClipboard(hwnd):
        raise OSError("剪贴板不可用")
    try:
        if not user.EmptyClipboard():
            raise OSError()
        for fmt,raw in items:
            mem=kernel.GlobalAlloc(2,len(raw))
            if not mem:
                raise OSError()
            try:
                address=kernel.GlobalLock(mem)
                if not address:
                    raise OSError()
                c.memmove(address,raw,len(raw))
                kernel.GlobalUnlock(mem)
                if not user.SetClipboardData(fmt,mem):
                    raise OSError()
                mem=None
            finally:
                if mem:
                    kernel.GlobalFree(mem)
    finally:
        user.CloseClipboard()

