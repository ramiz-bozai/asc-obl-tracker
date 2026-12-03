from server.schema import CONFIG_TABLES, OPS_TABLES, pg_ddl


def test_every_table_gets_drop_create_and_comments():
    for schema, tables in (("reference", CONFIG_TABLES), ("tracker", OPS_TABLES)):
        for name, spec in tables.items():
            stmts = pg_ddl(schema, name, spec)
            assert stmts[0] == f"DROP TABLE IF EXISTS {schema}.{name} CASCADE"
            assert stmts[1].startswith(f"CREATE TABLE {schema}.{name} (")
            assert len(stmts) == 3 + len(spec["columns"])


def test_types_are_postgres_types():
    stmts = pg_ddl("tracker", "mode_event", OPS_TABLES["mode_event"])
    create = stmts[1]
    assert "seq bigint" in create
    assert "event_ts timestamptz" in create
    assert "local_date date" in create
    assert "is_backfill boolean" in create
    assert "STRING" not in create and "TIMESTAMP," not in create


def test_quotes_in_comments_are_escaped():
    spec = {"comment": "Owner's table", "columns": [("a", "STRING", "it's fine")]}
    stmts = pg_ddl("reference", "x", spec)
    assert "IS 'Owner''s table'" in stmts[2]
    assert "IS 'it''s fine'" in stmts[3]
