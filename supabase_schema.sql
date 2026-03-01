-- =============================================================================
-- DataPilot: Supabase PostgreSQL Schema
-- Phase 1: Connect & Receive (Commerce Domain)
-- =============================================================================
-- 
-- ARCHITECTURAL NOTES:
-- 1. Clerk handles auth. We sync a minimal user profile via Clerk webhooks.
-- 2. OAuth tokens for integrations are stored in Doppler, NOT in this DB.
--    The `integrations` table stores only the connection metadata and a 
--    Doppler secret reference key.
-- 3. RLS policies are defined but bypassed by the FastAPI backend using
--    the Supabase service-role key for background/Celery tasks.
-- =============================================================================

-- 0. Extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. Custom ENUM types
CREATE TYPE integration_provider AS ENUM ('shopify', 'meta_ads', 'ga4');
CREATE TYPE integration_status   AS ENUM ('pending', 'connected', 'error', 'revoked');
CREATE TYPE schedule_frequency    AS ENUM ('weekly', 'monthly');
CREATE TYPE schedule_day          AS ENUM ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday');
CREATE TYPE report_status         AS ENUM ('queued', 'running', 'completed', 'failed');
CREATE TYPE workspace_role        AS ENUM ('owner', 'admin', 'member');

-- =============================================================================
-- 2. USERS (Synced from Clerk via webhook)
-- =============================================================================
-- We do NOT own user auth. Clerk does. This table is a local projection
-- of the Clerk user, populated by a webhook handler on user.created / user.updated.
-- `clerk_user_id` is the foreign key back to Clerk's system.

CREATE TABLE users (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    clerk_user_id   TEXT NOT NULL UNIQUE,               -- Clerk's user ID (e.g., "user_2abc...")
    email           TEXT NOT NULL,
    full_name       TEXT,
    avatar_url      TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_users_clerk_id ON users(clerk_user_id);

-- =============================================================================
-- 3. WORKSPACES
-- =============================================================================
-- A workspace is the top-level organizational unit. A user creates a workspace
-- during onboarding. Integrations and schedules belong to a workspace, not a user.
-- This allows future multi-user collaboration on the same data sources.

CREATE TABLE workspaces (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name            TEXT NOT NULL,
    slug            TEXT NOT NULL UNIQUE,                -- URL-friendly identifier
    domain_mode     TEXT NOT NULL,                       -- e.g., 'commerce' or 'ad-tech'
    created_by      UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_workspaces_slug ON workspaces(slug);
CREATE INDEX idx_workspaces_created_by ON workspaces(created_by);

-- =============================================================================
-- 4. WORKSPACE MEMBERS (Join table: Users <-> Workspaces)
-- =============================================================================
-- Enables multi-user workspaces. The creator gets 'owner' role automatically.
-- Phase 1: Single user per workspace, but the schema supports growth.

CREATE TABLE workspace_members (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role            workspace_role NOT NULL DEFAULT 'owner',
    joined_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE(workspace_id, user_id)                       -- A user can only be a member once
);

CREATE INDEX idx_wm_workspace ON workspace_members(workspace_id);
CREATE INDEX idx_wm_user ON workspace_members(user_id);

-- =============================================================================
-- 5. INTEGRATIONS (Connection metadata only — tokens live in Doppler)
-- =============================================================================
-- Each row represents a connected data source (Shopify store, Meta Ad account, 
-- GA4 property). The `doppler_secret_ref` column stores the key name used to 
-- retrieve the actual OAuth tokens from Doppler at runtime.
--
-- SECURITY: No access_token or refresh_token columns exist by design.

CREATE TABLE integrations (
    id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id        UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    provider            integration_provider NOT NULL,
    status              integration_status NOT NULL DEFAULT 'pending',
    
    -- Provider-specific identifiers (non-secret metadata)
    provider_account_id TEXT,                            -- e.g., Shopify store domain, Meta Ad Account ID, GA4 Property ID
    provider_account_name TEXT,                          -- Human-readable name for UI display
    
    -- Reference to Doppler secret (NOT the token itself)
    doppler_secret_ref  TEXT,                            -- e.g., "SHOPIFY_TOKEN_ws_abc123"
    
    -- Metadata
    scopes              TEXT[],                          -- OAuth scopes granted
    connected_at        TIMESTAMPTZ,
    last_synced_at      TIMESTAMPTZ,                    -- Last successful data fetch
    error_message       TEXT,                            -- Last error if status='error'
    
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- A workspace can only have one connection per provider+account combo
    UNIQUE(workspace_id, provider, provider_account_id)
);

CREATE INDEX idx_integrations_workspace ON integrations(workspace_id);
CREATE INDEX idx_integrations_provider ON integrations(provider);
CREATE INDEX idx_integrations_status ON integrations(status);

-- =============================================================================
-- 6. SCHEDULES (When to generate and email reports)
-- =============================================================================
-- Each workspace can have one active schedule. The schedule defines:
-- - Frequency (weekly or monthly)
-- - Day of week (for weekly) or day of month (for monthly)
-- - Time of day (UTC)
-- - Recipient email(s)
--
-- The Celery beat scheduler reads this table to determine which jobs to enqueue.

CREATE TABLE schedules (
    id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id        UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    is_active           BOOLEAN NOT NULL DEFAULT true,
    
    frequency           schedule_frequency NOT NULL DEFAULT 'weekly',
    day_of_week         schedule_day,                    -- For weekly schedules
    day_of_month        SMALLINT CHECK (day_of_month BETWEEN 1 AND 28),  -- For monthly (capped at 28 to avoid edge cases)
    time_utc            TIME NOT NULL DEFAULT '09:00',   -- When to trigger the report (UTC)
    timezone            TEXT NOT NULL DEFAULT 'UTC',      -- User's timezone for display purposes
    
    -- Delivery
    recipient_emails    TEXT[] NOT NULL,                  -- Who gets the report email
    
    -- Tracking
    next_run_at         TIMESTAMPTZ,                     -- Pre-calculated next execution time
    last_run_at         TIMESTAMPTZ,                     -- When the schedule last fired
    
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- One active schedule per workspace (enforced at app level too)
    UNIQUE(workspace_id)
);

CREATE INDEX idx_schedules_next_run ON schedules(next_run_at) WHERE is_active = true;
CREATE INDEX idx_schedules_workspace ON schedules(workspace_id);

-- =============================================================================
-- 7. REPORT LOGS (Execution history for each generated report)
-- =============================================================================
-- Every time a report is generated (by Celery task), we log the execution.
-- This is the audit trail: what was generated, when, and what happened.

CREATE TABLE report_logs (
    id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id        UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    schedule_id         UUID REFERENCES schedules(id) ON DELETE SET NULL,  -- NULL if triggered manually
    
    status              report_status NOT NULL DEFAULT 'queued',
    
    -- Report artifacts (Supabase Storage paths or URLs)
    pptx_storage_path   TEXT,                            -- Path in Supabase Storage bucket
    pdf_storage_path    TEXT,                            
    
    -- Execution metadata
    started_at          TIMESTAMPTZ,
    completed_at        TIMESTAMPTZ,
    duration_seconds    INTEGER,
    error_message       TEXT,                            -- Error details if status='failed'
    
    -- Data snapshot info (which date range was covered)
    report_period_start DATE,
    report_period_end   DATE,
    
    -- Delivery tracking
    email_sent          BOOLEAN DEFAULT false,
    email_sent_at       TIMESTAMPTZ,
    
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_report_logs_workspace ON report_logs(workspace_id);
CREATE INDEX idx_report_logs_status ON report_logs(status);
CREATE INDEX idx_report_logs_created ON report_logs(created_at DESC);

-- =============================================================================
-- 8. ROW LEVEL SECURITY (RLS) POLICIES
-- =============================================================================
-- These policies ensure that users can only see data belonging to their 
-- workspaces. The FastAPI backend uses a service-role key that bypasses RLS
-- for background tasks (Celery workers, webhook handlers).

ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspaces ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspace_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE integrations ENABLE ROW LEVEL SECURITY;
ALTER TABLE schedules ENABLE ROW LEVEL SECURITY;
ALTER TABLE report_logs ENABLE ROW LEVEL SECURITY;

-- Users can read their own profile
CREATE POLICY users_self_read ON users
    FOR SELECT USING (clerk_user_id = auth.jwt() ->> 'sub');

-- Users can read workspaces they are members of
CREATE POLICY workspaces_member_read ON workspaces
    FOR SELECT USING (
        id IN (SELECT workspace_id FROM workspace_members WHERE user_id = (
            SELECT id FROM users WHERE clerk_user_id = auth.jwt() ->> 'sub'
        ))
    );

-- Members can read their own membership
CREATE POLICY wm_self_read ON workspace_members
    FOR SELECT USING (
        user_id = (SELECT id FROM users WHERE clerk_user_id = auth.jwt() ->> 'sub')
    );

-- Integrations visible to workspace members
CREATE POLICY integrations_member_read ON integrations
    FOR SELECT USING (
        workspace_id IN (SELECT workspace_id FROM workspace_members WHERE user_id = (
            SELECT id FROM users WHERE clerk_user_id = auth.jwt() ->> 'sub'
        ))
    );

-- Schedules visible to workspace members
CREATE POLICY schedules_member_read ON schedules
    FOR SELECT USING (
        workspace_id IN (SELECT workspace_id FROM workspace_members WHERE user_id = (
            SELECT id FROM users WHERE clerk_user_id = auth.jwt() ->> 'sub'
        ))
    );

-- Report logs visible to workspace members
CREATE POLICY report_logs_member_read ON report_logs
    FOR SELECT USING (
        workspace_id IN (SELECT workspace_id FROM workspace_members WHERE user_id = (
            SELECT id FROM users WHERE clerk_user_id = auth.jwt() ->> 'sub'
        ))
    );

-- =============================================================================
-- 9. TRIGGER: Auto-update `updated_at` timestamps
-- =============================================================================

CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER set_updated_at_users
    BEFORE UPDATE ON users FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER set_updated_at_workspaces
    BEFORE UPDATE ON workspaces FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER set_updated_at_integrations
    BEFORE UPDATE ON integrations FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER set_updated_at_schedules
    BEFORE UPDATE ON schedules FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- =============================================================================
-- END OF SCHEMA
-- =============================================================================
