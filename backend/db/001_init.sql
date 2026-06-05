CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

CREATE TABLE IF NOT EXISTS source_collections (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name TEXT NOT NULL UNIQUE,
    domain TEXT NOT NULL,
    description TEXT,
    authority_level INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS documents (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    collection_id UUID NOT NULL REFERENCES source_collections(id),
    title TEXT NOT NULL,
    author TEXT,
    language TEXT NOT NULL DEFAULT 'en',
    source_type TEXT NOT NULL,
    canonical_ref TEXT,
    url TEXT,
    rights_status TEXT NOT NULL DEFAULT 'unknown',
    rights_notes TEXT,
    metadata JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS document_chunks (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    section_ref TEXT,
    title_path TEXT[],
    content TEXT NOT NULL,
    token_count INTEGER,
    metadata JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(document_id, chunk_index)
);

CREATE TABLE IF NOT EXISTS chunk_embeddings (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    chunk_id UUID NOT NULL REFERENCES document_chunks(id) ON DELETE CASCADE,
    embedding_model TEXT NOT NULL,
    embedding vector(1536) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(chunk_id, embedding_model)
);

CREATE TABLE IF NOT EXISTS user_queries (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id TEXT,
    query_text TEXT NOT NULL,
    detected_intent TEXT,
    risk_level TEXT NOT NULL DEFAULT 'normal',
    route JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS answers (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    query_id UUID NOT NULL REFERENCES user_queries(id) ON DELETE CASCADE,
    final_answer TEXT NOT NULL,
    confidence_level TEXT NOT NULL DEFAULT 'medium',
    doctrinal_status TEXT,
    citations JSONB NOT NULL DEFAULT '[]',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS document_chunks_content_trgm_idx
ON document_chunks USING gin (content gin_trgm_ops);

CREATE INDEX IF NOT EXISTS chunk_embeddings_vector_idx
ON chunk_embeddings USING ivfflat (embedding vector_cosine_ops)
WITH (lists = 100);

INSERT INTO source_collections (name, domain, description, authority_level)
VALUES
('Scripture', 'scripture', 'Biblical texts used for Catholic theological grounding', 100),
('Catechism', 'catechism', 'Catechism of the Catholic Church metadata / permitted content', 95),
('Canon Law', 'canon_law', 'Code of Canon Law and related legal sources', 85),
('Magisterium', 'magisterium', 'Councils, encyclicals, and papal documents', 90),
('Church Fathers', 'church_fathers', 'Patristic writings and early Christian sources', 75),
('Pastoral Guidance', 'pastoral', 'Pastoral explanations and user-facing guidance', 50)
ON CONFLICT (name) DO NOTHING;

WITH scripture_collection AS (
    SELECT id FROM source_collections WHERE name = 'Scripture'
),
douay_rheims AS (
    INSERT INTO documents (
        collection_id,
        title,
        author,
        language,
        source_type,
        canonical_ref,
        url,
        rights_status,
        rights_notes,
        metadata
    )
    SELECT
        scripture_collection.id,
        'Douay-Rheims Bible',
        'Public domain Catholic Bible translation',
        'en',
        'bible',
        'Douay-Rheims',
        'https://www.drbo.org/',
        'public_domain',
        'Public-domain Catholic English Bible translation used for MVP local Scripture grounding.',
        '{"translation":"Douay-Rheims","domain":"scripture"}'::jsonb
    FROM scripture_collection
    WHERE NOT EXISTS (
        SELECT 1 FROM documents WHERE title = 'Douay-Rheims Bible' AND source_type = 'bible'
    )
    RETURNING id
),
bible_document AS (
    SELECT id FROM douay_rheims
    UNION ALL
    SELECT id FROM documents WHERE title = 'Douay-Rheims Bible' AND source_type = 'bible'
    LIMIT 1
)
INSERT INTO document_chunks (
    document_id,
    chunk_index,
    section_ref,
    title_path,
    content,
    token_count,
    metadata
)
SELECT bible_document.id, seed.chunk_index, seed.section_ref, seed.title_path, seed.content, seed.token_count, seed.metadata
FROM bible_document
CROSS JOIN (
    VALUES
    (
        1,
        'John 6:53-56',
        ARRAY['New Testament', 'John', 'Chapter 6'],
        'Then Jesus said to them: Amen, amen I say unto you: Except you eat the flesh of the Son of man, and drink his blood, you shall not have life in you. He that eateth my flesh, and drinketh my blood, hath everlasting life: and I will raise him up in the last day. For my flesh is meat indeed: and my blood is drink indeed. He that eateth my flesh, and drinketh my blood, abideth in me, and I in him.',
        79,
        '{"topic":"eucharist"}'::jsonb
    ),
    (
        2,
        'Matthew 16:18-19',
        ARRAY['New Testament', 'Matthew', 'Chapter 16'],
        'And I say to thee: That thou art Peter; and upon this rock I will build my church, and the gates of hell shall not prevail against it. And I will give to thee the keys of the kingdom of heaven. And whatsoever thou shalt bind upon earth, it shall be bound also in heaven: and whatsoever thou shalt loose on earth, it shall be loosed also in heaven.',
        70,
        '{"topic":"church_authority"}'::jsonb
    ),
    (
        3,
        'Luke 1:28',
        ARRAY['New Testament', 'Luke', 'Chapter 1'],
        'And the angel being come in, said unto her: Hail, full of grace, the Lord is with thee: blessed art thou among women.',
        25,
        '{"topic":"mary"}'::jsonb
    ),
    (
        4,
        'Luke 1:42-43',
        ARRAY['New Testament', 'Luke', 'Chapter 1'],
        'And she cried out with a loud voice, and said: Blessed art thou among women, and blessed is the fruit of thy womb. And whence is this to me, that the mother of my Lord should come to me?',
        41,
        '{"topic":"mary"}'::jsonb
    ),
    (
        5,
        '2 Timothy 3:16-17',
        ARRAY['New Testament', '2 Timothy', 'Chapter 3'],
        'All scripture, inspired of God, is profitable to teach, to reprove, to correct, to instruct in justice, That the man of God may be perfect, furnished to every good work.',
        32,
        '{"topic":"scripture"}'::jsonb
    ),
    (
        6,
        'James 2:24',
        ARRAY['New Testament', 'James', 'Chapter 2'],
        'Do you see that by works a man is justified; and not by faith only?',
        15,
        '{"topic":"faith_and_works"}'::jsonb
    ),
    (
        7,
        'John 3:16-17',
        ARRAY['New Testament', 'John', 'Chapter 3'],
        'For God so loved the world, as to give his only begotten Son; that whosoever believeth in him, may not perish, but may have life everlasting. For God sent not his Son into the world, to judge the world, but that the world may be saved by him.',
        52,
        '{"topic":"salvation"}'::jsonb
    ),
    (
        8,
        'John 20:21-23',
        ARRAY['New Testament', 'John', 'Chapter 20'],
        'He said therefore to them again: Peace be to you. As the Father hath sent me, I also send you. When he had said this, he breathed on them; and he said to them: Receive ye the Holy Ghost. Whose sins you shall forgive, they are forgiven them; and whose sins you shall retain, they are retained.',
        61,
        '{"topic":"forgiveness"}'::jsonb
    )
) AS seed(chunk_index, section_ref, title_path, content, token_count, metadata)
ON CONFLICT (document_id, chunk_index) DO NOTHING;
