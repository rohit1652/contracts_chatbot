-- Migration: Initial Schema
-- Version: 1
-- Description: Create the initial database schema with pgvector support

-- Enable pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;

-- Create schema for personal apps
CREATE SCHEMA IF NOT EXISTS personal_apps;

-- Create table for contract clause embeddings
CREATE TABLE IF NOT EXISTS personal_apps.contracts_clause_embeddings (
    id SERIAL PRIMARY KEY,
    content TEXT NOT NULL,
    embedding_value vector(1536), -- OpenAI text-embedding-3-small dimension
    doc_name VARCHAR(255) NOT NULL,
    created_by VARCHAR(100),
    creation_date DATE,
    last_updated_by VARCHAR(100),
    last_update_date DATE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create index for similarity search
CREATE INDEX IF NOT EXISTS contracts_clause_embeddings_embedding_idx
ON personal_apps.contracts_clause_embeddings
USING ivfflat (embedding_value vector_cosine_ops)
WITH (lists = 100);

-- Create index for document name queries
CREATE INDEX IF NOT EXISTS contracts_clause_embeddings_doc_name_idx
ON personal_apps.contracts_clause_embeddings(doc_name);

-- Create function to update updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Create trigger to automatically update updated_at
DROP TRIGGER IF EXISTS update_contracts_clause_embeddings_updated_at ON personal_apps.contracts_clause_embeddings;
CREATE TRIGGER update_contracts_clause_embeddings_updated_at
    BEFORE UPDATE ON personal_apps.contracts_clause_embeddings
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();
