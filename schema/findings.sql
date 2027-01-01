-- Empty schema for data-private/findings.sqlite (0 rows shipped). Generated from the private app schema; contains no content.
CREATE TABLE finding(
  id text primary key,            -- check id (W4, O14...) or RT:<panel>
  check_id text not null,
  error_class text not null,      -- missing target, versification difference, duplicate, schema declaration mismatch, runtime panel mismatch, ...
  cause text,
  severity text not null,         -- error / warn / info
  object_type text,               -- affected object type or table
  source text,                    -- provenance
  count integer not null,
  examples text,                  -- JSON list of example ids/refs
  first_seen text not null,
  last_seen text not null,
  status text not null,           -- open / expected / fixed
  note text
);
CREATE TABLE finding_event(
  n integer primary key autoincrement, at text not null, finding_id text, event text, detail text
);
CREATE TABLE ticket(
  id text primary key,            -- BE36-T01...
  finding_id text not null references finding(id),
  title text not null,
  class text not null,
  severity text not null,
  affected text,
  proposed_fix text,
  status text not null,           -- open / in progress / fixed / verified / won't fix
  verification text,
  priority integer not null default 50,
  created text not null,
  updated text not null
);
CREATE INDEX finding_class on finding(error_class);
CREATE INDEX finding_event_fid on finding_event(finding_id);
CREATE INDEX finding_obj on finding(object_type);
CREATE INDEX finding_sev on finding(severity);
CREATE INDEX finding_src on finding(source);
CREATE INDEX finding_status on finding(status);
CREATE INDEX ticket_class on ticket(class);
CREATE INDEX ticket_finding on ticket(finding_id);
CREATE INDEX ticket_status on ticket(status);
