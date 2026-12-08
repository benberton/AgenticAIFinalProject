-- Runs once, when the database volume is first created.
CREATE EXTENSION IF NOT EXISTS vector;

-- One row per museum object. `content` is the text that was embedded and is
-- what the story agent gets back as context.
CREATE TABLE IF NOT EXISTS objects (
    id          text PRIMARY KEY,          -- collection + inventory number
    collection  text NOT NULL,             -- patolu | drenowatz | himmelheber | kamerun
    inventory   text NOT NULL,             -- Rietberg inventory number
    title       text NOT NULL,
    object_type text,
    culture     text,                      -- place / culture of origin
    date_label  text,
    material    text,
    url         text,                      -- page in Rietberg's online collection, if known
    image_url   text,
    license     text,
    content     text NOT NULL,
    metadata    jsonb NOT NULL DEFAULT '{}',
    embedding   vector(1024),              -- bge-m3
    -- Guide text for objects on the exhibition floor (see rag/guide_text.py)
    facts        jsonb,                    -- look / context / detail
    tags         text[],
    aliases      text[],
    visual_hint  text,
    guide_status text,                     -- curated | synthetic
    priority     int,                      -- the museum's must-see objects, 1 first
    -- What it shows, its uses and themes, for search by interest (tools/build_profiles.py)
    profile           jsonb,
    profile_embedding vector(1024)
);

CREATE INDEX IF NOT EXISTS objects_embedding_idx
    ON objects USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS objects_collection_idx ON objects (collection);
CREATE INDEX IF NOT EXISTS objects_fts_idx
    ON objects USING gin (to_tsvector('german', content));
