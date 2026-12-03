"""Repository layer: 只读查询已落库的业务数据。

与 ``app/data`` 的区别：
* ``app/data`` 是**外部数据源适配器**（DataProvider），负责联网抓取原始行情。
* ``app/repo`` 是**本地只读查询**，读策略已经算好的结果，不负责采集。
"""
