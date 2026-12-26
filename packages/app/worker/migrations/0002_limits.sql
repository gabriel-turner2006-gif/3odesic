-- The limits are reserved before a graph is stored, in one transaction (worker/share.ts,
-- reserve): its last statement inserts a NULL here when a count is past its limit, which fails
-- the transaction. The table stays empty.
CREATE TABLE guard (ok INTEGER NOT NULL);

-- Senders are counted in counts ('sender:<day>:<hash>'), which taking a link down doesn't lower,
-- instead of from the graphs they still have.
DROP INDEX graphs_sender;
ALTER TABLE graphs DROP COLUMN sender;
