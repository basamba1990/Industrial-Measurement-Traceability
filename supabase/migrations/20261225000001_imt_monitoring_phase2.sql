-- Additive Monitoring & Evaluation phase 2 extension. Not applied by this change.
-- No existing policies or metrology tables are changed.
alter table imt.monitoring_projects add column if not exists manager text;
alter table imt.monitoring_projects alter column status set default 'planned';

alter table imt.monitoring_indicators add column if not exists category text;
alter table imt.monitoring_indicators add column if not exists periodicity text;
alter table imt.monitoring_indicators add column if not exists method text;
alter table imt.monitoring_indicators add column if not exists direction text not null default 'higher';
alter table imt.monitoring_indicators drop constraint if exists monitoring_indicators_direction_check;
alter table imt.monitoring_indicators add constraint monitoring_indicators_direction_check
  check (direction in ('higher', 'higher_is_better', 'lower_is_better'));

-- Retain legacy values for existing rows while new API writes use the four requested states.
alter table imt.monitoring_projects drop constraint if exists monitoring_projects_status_check;
alter table imt.monitoring_projects add constraint monitoring_projects_status_check
  check (status in ('planned', 'active', 'completed', 'suspended', 'draft', 'closed'));

alter table imt.monitoring_quality_issues add column if not exists project_id uuid;
alter table imt.monitoring_quality_issues add column if not exists indicator_id uuid;
alter table imt.monitoring_quality_issues add column if not exists period text;
alter table imt.monitoring_quality_issues add column if not exists region text;
alter table imt.monitoring_quality_issues add column if not exists observation_ids uuid[];
alter table imt.monitoring_quality_issues drop constraint if exists monitoring_quality_issues_code_check;
alter table imt.monitoring_quality_issues add constraint monitoring_quality_issues_code_check
  check (code in (
    'missing_value', 'duplicate_observation', 'invalid_format',
    'inconsistent_value', 'achievement_over_100', 'negative_value', 'missing_source'
  ));
