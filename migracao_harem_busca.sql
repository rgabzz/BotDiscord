-- Migração das funções novas (o bot já faz isso sozinho ao iniciar; este arquivo é só pra rodar na mão no Neon).

-- Perfil do harem ($harem nome / cor / descricao / foto)
ALTER TABLE jogadores ADD COLUMN IF NOT EXISTS harem_nome      TEXT;
ALTER TABLE jogadores ADD COLUMN IF NOT EXISTS harem_descricao TEXT;
ALTER TABLE jogadores ADD COLUMN IF NOT EXISTS harem_cor       INTEGER;
ALTER TABLE jogadores ADD COLUMN IF NOT EXISTS harem_favorita  INTEGER;  -- character_id da waifu da foto

-- Ouro diário ($daily): quando foi o último resgate
ALTER TABLE jogadores ADD COLUMN IF NOT EXISTS ultimo_daily BIGINT NOT NULL DEFAULT 0;

-- Emoji do ouro por servidor ($emoji)
CREATE TABLE IF NOT EXISTS config_servidor (
    guild_id BIGINT PRIMARY KEY,
    emoji    TEXT   NOT NULL
);

-- Busca por obra
CREATE INDEX IF NOT EXISTS personagens_series_idx ON personagens (series);

-- Busca rápida por nome/obra ($buscar, $serie)
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE INDEX IF NOT EXISTS personagens_name_trgm_idx   ON personagens USING gin (name   gin_trgm_ops);
CREATE INDEX IF NOT EXISTS personagens_series_trgm_idx ON personagens USING gin (series gin_trgm_ops);
