-- EDGEdb PostgreSQL schema. One set of tables, rows scoped by `catalog`.
-- Loaded by pg/etl.mjs from the local SQLite receipts; served by pg/api.mjs.
-- No secrets in this file: the API reads credentials from EDGEDB_PG_* env vars.

CREATE TABLE IF NOT EXISTS edb_catalogs (
  catalog        text PRIMARY KEY,
  snapshot       text NOT NULL,
  generation     text,
  build          text,
  release        text,
  edge_count     bigint,
  imported_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS edb_names (
  catalog  text  NOT NULL,
  k        text  NOT NULL,
  name     text,
  origin   text
);
CREATE INDEX IF NOT EXISTS edb_idx_names_cat_k     ON edb_names (catalog, k);
CREATE INDEX IF NOT EXISTS edb_idx_names_cat_name  ON edb_names (catalog, lower(name));

CREATE TABLE IF NOT EXISTS edb_edges (
  catalog  text  NOT NULL,
  src      text  NOT NULL,
  dst      text  NOT NULL,
  sid      bigint,
  ordinal  bigint,
  pos      bigint,
  label    text,
  verb     text,
  location text
);
CREATE INDEX IF NOT EXISTS edb_idx_edges_cat_src ON edb_edges (catalog, src);
CREATE INDEX IF NOT EXISTS edb_idx_edges_cat_dst ON edb_edges (catalog, dst);
CREATE INDEX IF NOT EXISTS edb_idx_edges_cat_dst_src ON edb_edges (catalog, dst, src);

CREATE TABLE IF NOT EXISTS edb_providers (
  catalog   text  NOT NULL,
  k         text  NOT NULL,
  sid       bigint,
  ordinal   bigint,
  digest    text,
  stored_size bigint,
  raw_size    bigint,
  seg_lo      bigint,
  seg_hi      bigint
);
CREATE INDEX IF NOT EXISTS edb_idx_providers_cat_k ON edb_providers (catalog, k);

CREATE TABLE IF NOT EXISTS edb_inspections (
  catalog  text NOT NULL,
  sid      bigint,
  ordinal  bigint,
  k        text,
  status   text,
  kind     text,
  version  bigint,
  flags    bigint,
  imports  bigint
);
CREATE INDEX IF NOT EXISTS edb_idx_inspections_cat_k ON edb_inspections (catalog, k);
CREATE INDEX IF NOT EXISTS edb_idx_inspections_cat_status ON edb_inspections (catalog, status);

CREATE TABLE IF NOT EXISTS edb_sources (
  catalog      text NOT NULL,
  id           bigint,
  name         text,
  stamp        text,
  header       text,
  idx          text,
  size         bigint,
  total        bigint,
  distinct_ids bigint
);

CREATE TABLE IF NOT EXISTS edb_meta (
  catalog text NOT NULL,
  k       text NOT NULL,
  v       text
);

-- Classification layer (planning/classifications.json): one row per key per catalog.
CREATE TABLE IF NOT EXISTS edb_classifications (
  catalog     text NOT NULL,
  key         text NOT NULL,
  review      text,
  kind        text,
  data_type   text,
  explanation text,
  evidence    jsonb,
  PRIMARY KEY (catalog, key)
);
CREATE INDEX IF NOT EXISTS edb_idx_classifications_cat_review ON edb_classifications (catalog, review);

-- P6 decoded scenes.
CREATE TABLE IF NOT EXISTS edb_scenes (
  sid          bigint,
  ordinal      bigint,
  k            text,
  path         text,
  sha          text,
  chunks       bigint,
  entry_points bigint,
  exit_points  bigint
);
CREATE INDEX IF NOT EXISTS edb_idx_scenes_k ON edb_scenes (k);

CREATE TABLE IF NOT EXISTS edb_scene_callers (
  scene_key      text,
  caller_sid     bigint,
  caller_ordinal bigint,
  caller_chunk   bigint,
  caller_node_id bigint,
  caller_path    text,
  socket_count   bigint
);
CREATE INDEX IF NOT EXISTS edb_idx_scene_callers_key ON edb_scene_callers (scene_key);

-- P6 decoded quests.
CREATE TABLE IF NOT EXISTS edb_quest_resources (
  sid     bigint, ordinal bigint, k text, path text, root text, sha text,
  chunks  bigint, graphs  bigint
);
CREATE INDEX IF NOT EXISTS edb_idx_quest_resources_k ON edb_quest_resources (k);

CREATE TABLE IF NOT EXISTS edb_quest_nodes (
  sid bigint, ordinal bigint, chunk bigint, class text, node_id bigint,
  socket_count bigint, target_key text, target_kind text
);
CREATE INDEX IF NOT EXISTS edb_idx_quest_nodes_sid ON edb_quest_nodes (sid, ordinal);
CREATE INDEX IF NOT EXISTS edb_idx_quest_nodes_target ON edb_quest_nodes (target_key);

CREATE TABLE IF NOT EXISTS edb_quest_connections (
  sid bigint, ordinal bigint, chunk bigint,
  src_socket_chunk bigint, dst_socket_chunk bigint
);
CREATE INDEX IF NOT EXISTS edb_idx_quest_conn_sid ON edb_quest_connections (sid, ordinal);

CREATE TABLE IF NOT EXISTS edb_quest_sockets (
  sid bigint, ordinal bigint, chunk bigint, owner_chunk bigint,
  name text, socket_type text
);
CREATE INDEX IF NOT EXISTS edb_idx_quest_sockets_sid ON edb_quest_sockets (sid, ordinal);

CREATE TABLE IF NOT EXISTS edb_quest_facts (
  sid bigint, ordinal bigint, chunk bigint, role text, fact_name text,
  comparison text, value bigint, set_exact bigint
);
CREATE INDEX IF NOT EXISTS edb_idx_quest_facts_sid ON edb_quest_facts (sid, ordinal);

-- P7 world/spatial study.
CREATE TABLE IF NOT EXISTS edb_worlds (
  sid bigint, ordinal bigint, k text, path text, root text, sha text,
  version bigint, min_x double precision
);

CREATE TABLE IF NOT EXISTS edb_world_blocks (
  sid bigint, ordinal bigint, k text, path text, sha text,
  grid_cell bigint, descriptor_count bigint
);

CREATE TABLE IF NOT EXISTS edb_world_sectors (
  sid bigint, ordinal bigint, k text, path text, sha text,
  chunks bigint, category text, version bigint
);
CREATE INDEX IF NOT EXISTS edb_idx_world_sectors_k ON edb_world_sectors (k);

CREATE TABLE IF NOT EXISTS edb_world_sector_descriptors (
  block_sid bigint, block_ordinal bigint, desc_idx bigint, sector_key text,
  category text, block_grid_cell bigint, num_node_ranges bigint, variant_count bigint
);
CREATE INDEX IF NOT EXISTS edb_idx_world_desc_sector ON edb_world_sector_descriptors (sector_key);

CREATE TABLE IF NOT EXISTS edb_world_sector_variants (
  block_sid bigint, block_ordinal bigint, desc_idx bigint, var_idx bigint,
  sector_key text, node_ref text, variant_id bigint, name text
);
CREATE INDEX IF NOT EXISTS edb_idx_world_var_sector ON edb_world_sector_variants (sector_key);

CREATE TABLE IF NOT EXISTS edb_world_inplace_contents (
  sid bigint, ordinal bigint, k text, path text, sha text, inplace_resources_count bigint
);

CREATE TABLE IF NOT EXISTS edb_world_sector_node_classes (
  class text, count bigint
);
