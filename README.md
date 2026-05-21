# MCP Servers

自研的 3 个 Model Context Protocol Server，将专业软件能力封装为标准化 API 供 AI Agent 调用。

## Stata MCP Server
- 2 个工具：stata_run / stata_describe
- 通过 subprocess 调用 StataMP-64 执行批处理计量分析
- 自动日志解析 + 破坏性操作检测（save/replace/drop/erase）
- 支持 DID / 固定效应 / Fama-MacBeth / 中介效应等

## Obsidian MCP Server
- 7 个工具：search / read / write / list / get_structure / get_links / check_links
- 全文搜索、wikilink 双向链接分析、断链检测
- 路径遍历保护、正则 + 子目录范围限定

## Zotero MCP Server
- 2 个工具：zotero_query / zotero_tables
- 基于 SQLite 的文献数据库只读查询
- Schema 探查 + 递归 collection 路径查询
