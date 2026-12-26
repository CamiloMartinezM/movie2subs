# Use site2md for HTML and keep YIFY rules in the downloader

YIFY can put a subtitle archive URL in a button attribute that disappears during Markdown conversion. We use site2md's HTML extraction API to fetch one page at a time, parse it and resolve links. The downloader supplies the YIFY selectors, identifies movies and releases, validates destinations and handles ZIP downloads, so a change to YIFY needs a fix in only one repository.
