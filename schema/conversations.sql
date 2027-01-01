-- Empty schema for data-private/conversations.sqlite (0 rows shipped). Generated from the private app schema; contains no content.
CREATE TABLE conversation(id text primary key, title text, created text, updated text, summary text, summary_upto integer default 0, scope text);
CREATE TABLE turn(id integer primary key, conv_id text, seq integer, role text, text text, context text, meta text, created text);
CREATE INDEX turn_conv on turn(conv_id, seq);
