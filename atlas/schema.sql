-- Generated SQLite projects the catalogue and its separate attribution records.
-- Exact specifications are authoritative; the three grouping tables are caches.
PRAGMA foreign_keys=ON;
CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL) STRICT;
CREATE TABLE authors (author_id TEXT PRIMARY KEY, kind TEXT NOT NULL CHECK(kind IN ('human','ai','import')),
  name TEXT NOT NULL CHECK(length(trim(name))>0), provider TEXT, model TEXT, orcid TEXT UNIQUE,
  CHECK((kind='ai' AND provider IS NOT NULL AND length(trim(provider))>0 AND model IS NOT NULL AND length(trim(model))>0)
    OR (kind!='ai' AND provider IS NULL AND model IS NULL)),
  CHECK(orcid IS NULL OR (kind='human' AND length(trim(orcid))>0))) STRICT;
CREATE TABLE papers (paper_id TEXT PRIMARY KEY, arxiv TEXT UNIQUE, title TEXT NOT NULL, authors TEXT NOT NULL,
  extraction_status TEXT NOT NULL DEFAULT 'not_started' CHECK(extraction_status IN ('not_started','complete','unresolved')),
  extractor_provider TEXT CHECK(extractor_provider IN ('openai','anthropic')),
  extractor_model TEXT CHECK(extractor_model IS NULL OR length(trim(extractor_model))>0),
  extractor_reasoning TEXT CHECK(extractor_reasoning IN ('low','medium','high','xhigh','max')),
  CHECK((extractor_provider IS NULL)=(extractor_model IS NULL)),
  CHECK(extractor_reasoning IS NULL OR extractor_model IS NOT NULL)) STRICT;
CREATE TABLE publication_details (paper_id TEXT PRIMARY KEY REFERENCES papers,
  url TEXT NOT NULL, date TEXT, date_precision TEXT, author_names_json TEXT CHECK(json_valid(author_names_json))) STRICT;
CREATE TABLE semisimple_algebras (semisimple_id TEXT PRIMARY KEY, algebra TEXT NOT NULL, canonical_json TEXT NOT NULL CHECK(json_valid(canonical_json))) STRICT;
CREATE TABLE full_gauge_algebras (full_algebra_id TEXT PRIMARY KEY, algebra TEXT NOT NULL,
  semisimple_id TEXT NOT NULL REFERENCES semisimple_algebras, abelian_rank INTEGER NOT NULL CHECK(abelian_rank>=0),
  canonical_json TEXT NOT NULL CHECK(json_valid(canonical_json))) STRICT;
CREATE TABLE nonabelian_cores (core_id TEXT PRIMARY KEY, algebra TEXT NOT NULL,
  semisimple_id TEXT NOT NULL REFERENCES semisimple_algebras, canonical_json TEXT NOT NULL CHECK(json_valid(canonical_json))) STRICT;
CREATE TABLE entries (entry_id TEXT PRIMARY KEY, name TEXT NOT NULL,
  schema_version TEXT NOT NULL CHECK(schema_version IN ('field-content-2','field-content-3')),
  specification_json TEXT NOT NULL CHECK(json_valid(specification_json)),
  fingerprint TEXT NOT NULL UNIQUE, semisimple_id TEXT NOT NULL REFERENCES semisimple_algebras,
  full_algebra_id TEXT NOT NULL REFERENCES full_gauge_algebras, core_id TEXT NOT NULL REFERENCES nonabelian_cores,
  completion_assumed INTEGER CHECK(completion_assumed IN (0,1))) STRICT;
CREATE TABLE entry_papers (entry_id TEXT NOT NULL REFERENCES entries, paper_id TEXT NOT NULL REFERENCES papers,
  locators_json TEXT NOT NULL CHECK(json_valid(locators_json)), parameter_names_json TEXT NOT NULL CHECK(json_valid(parameter_names_json)),
  assumed_parts_json TEXT CHECK(assumed_parts_json IS NULL OR (json_valid(assumed_parts_json) AND json_type(assumed_parts_json)='object')),
  PRIMARY KEY(entry_id,paper_id)) STRICT;
CREATE TABLE entry_properties (entry_id TEXT PRIMARY KEY REFERENCES entries,
  fingerprint TEXT NOT NULL, properties_json TEXT NOT NULL CHECK(json_valid(properties_json))) STRICT;
-- Historical literature attribution is independent of atlas contributions.
CREATE TABLE entry_attributions (entry_id TEXT PRIMARY KEY REFERENCES entries,
  fingerprint TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('pending','researched','unresolved','needs_investigation')),
  attribution_json TEXT NOT NULL CHECK(json_valid(attribution_json))) STRICT;
CREATE TABLE entry_attribution_reviews (entry_id TEXT PRIMARY KEY REFERENCES entries,
  fingerprint TEXT NOT NULL, status TEXT NOT NULL, review_json TEXT NOT NULL CHECK(json_valid(review_json))) STRICT;
CREATE TABLE entry_contributions (entry_id TEXT NOT NULL REFERENCES entries,
  contribution_id TEXT NOT NULL, action TEXT NOT NULL CHECK(action IN ('proposed','added','reviewed')),
  occurred_at TEXT NOT NULL, actor_kind TEXT NOT NULL CHECK(actor_kind IN ('human','ai','import')),
  actor_name TEXT NOT NULL, provider TEXT, model TEXT, note TEXT,
  contribution_json TEXT NOT NULL CHECK(json_valid(contribution_json)),
  PRIMARY KEY(entry_id,contribution_id)) STRICT;
CREATE TABLE entry_authors (link_id TEXT PRIMARY KEY, entry_id TEXT NOT NULL REFERENCES entries,
  author_id TEXT NOT NULL REFERENCES authors,
  role TEXT NOT NULL CHECK(role IN ('paper_author','original_proposer','literature_proposer','earliest_paper_author','atlas_proposer','atlas_adder','reviewer')),
  date TEXT, date_precision TEXT CHECK(date_precision IN ('year','month','day','timestamp')),
  event_id TEXT, evidence_json TEXT NOT NULL CHECK(json_valid(evidence_json)), recorded_at TEXT,
  CHECK((date IS NULL)=(date_precision IS NULL)),
  CHECK(date IS NULL OR length(trim(date))>0)) STRICT;
CREATE TABLE aliases (alias_id TEXT PRIMARY KEY, entry_id TEXT NOT NULL REFERENCES entries, name TEXT NOT NULL) STRICT;
CREATE UNIQUE INDEX paper_author_entry ON entry_authors(entry_id,author_id) WHERE role='paper_author';
CREATE TABLE gauge_factors (entry_id TEXT NOT NULL REFERENCES entries, factor_id TEXT NOT NULL, position INTEGER NOT NULL CHECK(position>=0),
  family TEXT NOT NULL CHECK(family IN ('A','B','C','D','E','F','G','U1')), rank INTEGER NOT NULL,
  CHECK((family='A' AND rank>=1) OR (family='B' AND rank>=3) OR (family='C' AND rank>=2)
    OR (family='D' AND rank>=4) OR (family='E' AND rank IN (6,7,8)) OR (family='F' AND rank=4)
    OR (family='G' AND rank=2) OR (family='U1' AND rank=1)),
  PRIMARY KEY(entry_id,factor_id), UNIQUE(entry_id,position)) STRICT;
CREATE TABLE matter (entry_id TEXT NOT NULL REFERENCES entries, row_id INTEGER NOT NULL CHECK(row_id>=0),
  lorentz_json TEXT NOT NULL CHECK(json_valid(lorentz_json)), reality TEXT NOT NULL CHECK(reality IN ('none','real','complex','real_module','majorana')),
  copies INTEGER NOT NULL CHECK(copies>0), PRIMARY KEY(entry_id,row_id)) STRICT;
CREATE TABLE matter_representations (entry_id TEXT NOT NULL, row_id INTEGER NOT NULL, factor_id TEXT NOT NULL,
  dynkin_json TEXT CHECK(dynkin_json IS NULL OR json_valid(dynkin_json)),
  -- Decimal TEXT stores arbitrary-precision integers; no floats or expressions.
  charge TEXT CHECK(charge IS NULL OR charge='0' OR
    (length(charge)>0 AND charge NOT GLOB '*[^0-9]*' AND substr(charge,1,1) BETWEEN '1' AND '9') OR
    (length(charge)>1 AND substr(charge,1,1)='-' AND substr(charge,2) NOT GLOB '*[^0-9]*' AND substr(charge,2,1) BETWEEN '1' AND '9')),
  charge_expression TEXT,
  CHECK((dynkin_json IS NOT NULL)+(charge IS NOT NULL)+(charge_expression IS NOT NULL)=1),
  PRIMARY KEY(entry_id,row_id,factor_id), FOREIGN KEY(entry_id,row_id) REFERENCES matter,
  FOREIGN KEY(entry_id,factor_id) REFERENCES gauge_factors) STRICT;
CREATE TRIGGER representation_kind BEFORE INSERT ON matter_representations BEGIN
  SELECT CASE WHEN (SELECT family='U1' FROM gauge_factors WHERE entry_id=NEW.entry_id AND factor_id=NEW.factor_id)
      != (NEW.dynkin_json IS NULL) THEN RAISE(ABORT,'Dynkin labels for simple factors; charges for U(1)') END;
  SELECT CASE WHEN NEW.charge_expression IS NOT NULL AND
      (SELECT schema_version FROM entries WHERE entry_id=NEW.entry_id)!='field-content-3'
      THEN RAISE(ABORT,'Charge expressions require a parameterized entry') END;
END;
CREATE TRIGGER representation_kind_update BEFORE UPDATE ON matter_representations BEGIN
  SELECT CASE WHEN (SELECT family='U1' FROM gauge_factors WHERE entry_id=NEW.entry_id AND factor_id=NEW.factor_id)
      != (NEW.dynkin_json IS NULL) THEN RAISE(ABORT,'Dynkin labels for simple factors; charges for U(1)') END;
  SELECT CASE WHEN NEW.charge_expression IS NOT NULL AND
      (SELECT schema_version FROM entries WHERE entry_id=NEW.entry_id)!='field-content-3'
      THEN RAISE(ABORT,'Charge expressions require a parameterized entry') END;
END;
CREATE TABLE entry_parameters (entry_id TEXT NOT NULL REFERENCES entries, name TEXT NOT NULL, domain TEXT NOT NULL CHECK(domain='integer'),
  PRIMARY KEY(entry_id,name)) STRICT;
CREATE TABLE entry_constraints (entry_id TEXT NOT NULL REFERENCES entries, position INTEGER NOT NULL CHECK(position>=0), expression TEXT NOT NULL,
  PRIMARY KEY(entry_id,position)) STRICT;
CREATE VIEW entry_layers AS SELECT e.entry_id,e.semisimple_id,e.full_algebra_id,e.core_id,a.abelian_rank
  FROM entries e JOIN full_gauge_algebras a USING(full_algebra_id);
CREATE VIEW entry_identity AS SELECT e.entry_id,e.fingerprint,e.specification_json AS input_json,
  a.canonical_json AS algebra_signature FROM entries e JOIN full_gauge_algebras a USING(full_algebra_id);
CREATE INDEX paper_entries ON entry_papers(paper_id);
CREATE INDEX entries_semisimple ON entries(semisimple_id);
CREATE INDEX entries_full_algebra ON entries(full_algebra_id);
CREATE INDEX entries_core ON entries(core_id);
CREATE INDEX author_entries ON entry_authors(author_id);
