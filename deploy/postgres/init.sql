-- PostgreSQL initialization for Knowledge Base
-- Note: zhparser requires manual installation. If unavailable, fallback to simple Chinese config.

-- Create simple Chinese text search config as fallback
CREATE TEXT SEARCH CONFIGURATION chinese (COPY = simple);

-- Enable UUID generation
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Function to auto-populate search_vector on document INSERT/UPDATE
CREATE OR REPLACE FUNCTION documents_search_vector_update() RETURNS trigger AS $$
BEGIN
    NEW.search_vector :=
        setweight(to_tsvector('chinese', COALESCE(NEW.title, '')), 'A') ||
        setweight(to_tsvector('chinese', COALESCE(NEW.content, '')), 'B');
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Trigger to auto-update search_vector before insert or update of title/content
CREATE OR REPLACE TRIGGER trg_documents_search_vector
    BEFORE INSERT OR UPDATE OF title, content ON documents
    FOR EACH ROW
    EXECUTE FUNCTION documents_search_vector_update();
