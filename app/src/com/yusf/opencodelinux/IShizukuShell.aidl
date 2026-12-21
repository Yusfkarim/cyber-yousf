package com.yusf.opencodelinux;

interface IShizukuShell {
    String exec(String cmd) = 1;
    void destroy() = 16777114;
}
