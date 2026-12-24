-- Extra schema for the "everything" import: document store, typed extras, deep study,
-- generic structures importer manifest. All heavy structures live in the edb_ schema set.

-- Every planning/*.json as a JSONB document.
CREATE TABLE IF NOT EXISTS edb_documents (
  doc        text PRIMARY KEY,
  path       text,
  bytes      bigint,
  loaded_at  timestamptz DEFAULT now(),
  content    jsonb NOT NULL
);

-- P5 motion index: animsets, pairs, events (typed out of planning/p5-motion-index.json).
CREATE TABLE IF NOT EXISTS edb_p5_animsets (
  set_key     text, set_name text, pair_count bigint, event_count bigint, scene_edge_count bigint
);
CREATE TABLE IF NOT EXISTS edb_p5_pairs (
  set_key text, pair text, animation text, duration double precision, event_count bigint
);
CREATE TABLE IF NOT EXISTS edb_p5_events (
  pair text, idx bigint, type text, name text, start_frame double precision,
  duration_frames double precision, chunk bigint, offset_text text
);
CREATE INDEX IF NOT EXISTS edb_idx_p5_events_pair ON edb_p5_events (pair);
CREATE INDEX IF NOT EXISTS edb_idx_p5_pairs_set ON edb_p5_pairs (set_key);

-- P5xP6 join: direct scene -> anims edges (typed out of planning/p6-anim-join.json).
CREATE TABLE IF NOT EXISTS edb_anim_join_edges (
  scene_key text, scene_path text, scene_sid bigint, scene_ordinal bigint, edge_pos bigint,
  edge_label text, caller_count bigint, animset_key text, animset_name text,
  pair_count bigint, event_count bigint
);
CREATE INDEX IF NOT EXISTS edb_idx_aj_edges_scene ON edb_anim_join_edges (scene_key);
CREATE INDEX IF NOT EXISTS edb_idx_aj_edges_set ON edb_anim_join_edges (animset_key);

-- P8 predictions (typed out of planning/p8-exit.json).
CREATE TABLE IF NOT EXISTS edb_p8_predictions (
  id text, kind text, label text, runtime_claim boolean, session text, prediction jsonb
);

-- Deep study (from .local/deep/stock25-*.sqlite and stock251-*.sqlite).
CREATE TABLE IF NOT EXISTS edb_deep_result (
  catalog text, sid bigint, ordinal bigint, k text, status text, kind text,
  version bigint, flags bigint, imports bigint, embedded bigint, reason text, sha text
);
CREATE INDEX IF NOT EXISTS edb_idx_deep_result_k ON edb_deep_result (catalog, k);
CREATE TABLE IF NOT EXISTS edb_deep_links (
  catalog text, sid bigint, ordinal bigint, pos bigint, dst text, byte bigint,
  flags bigint, class_name text, path text, owners text
);
CREATE INDEX IF NOT EXISTS edb_idx_deep_links_sid ON edb_deep_links (catalog, sid, ordinal);
CREATE TABLE IF NOT EXISTS edb_deep_progress (
  catalog text, sid bigint, next bigint, idx text
);

-- Manifest for the generic structures importer.
CREATE TABLE IF NOT EXISTS edb_struct_import (
  schema_name text, table_name text, src_file text, rows bigint, bytes bigint,
  completed_at timestamptz DEFAULT now(),
  PRIMARY KEY (schema_name, table_name)
);
