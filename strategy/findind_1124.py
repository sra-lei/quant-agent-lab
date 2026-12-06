import sqlite3, glob, os
for db in glob.glob(os.path.expanduser('/home/ubuntu/zvt-home/*.db')) + glob.glob(os.path.expanduser('/home/ubuntu/zvt-home/data/em/*.db')):
    try:
        con = sqlite3.connect("file:%s?mode=ro" % db, uri=True)
        t = [r[0] for r in con.execute("select name from sqlite_master where type='table'")]
        hits = [x for x in t if 'indus' in x.lower() or 'sw' in x.lower()]
        if hits:
            print(db, hits)
        con.close()
    except Exception as e:
        pass
