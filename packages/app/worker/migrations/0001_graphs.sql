-- Share links (worker/share.ts). The graphs and their preview pictures are kept in R2.
CREATE TABLE graphs (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  -- 1 when a preview picture is kept (p/<id> in R2)
  preview INTEGER NOT NULL,
  -- what the graph and its picture take up in R2
  bytes INTEGER NOT NULL,
  -- SHA-256 of the key that takes the link down: only the browser that shared it has the key
  key TEXT NOT NULL,
  -- for the daily limit: a salted hash of the sharer's address and the day, cleared the next day
  sender TEXT NOT NULL,
  -- ms since 1970
  created INTEGER NOT NULL
);
CREATE INDEX graphs_sender ON graphs (sender);

-- running totals: 'bytes' (everything kept in R2) and 'day:YYYY-MM-DD' (links shared that day)
CREATE TABLE counts (name TEXT PRIMARY KEY, n INTEGER NOT NULL);

CREATE TABLE settings (name TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT INTO settings (name, value) VALUES ('salt', lower(hex(randomblob(32))));
