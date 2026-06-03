-- PostgreSQL initialization for Knowledge Base
-- Note: zhparser requires manual installation. If unavailable, fallback to simple Chinese config.

-- Create simple Chinese text search config as fallback
CREATE TEXT SEARCH CONFIGURATION chinese (COPY = simple);

-- Enable UUID generation
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
