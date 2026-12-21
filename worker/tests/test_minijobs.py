import minijobs
import minijobs_main
from minijob_sources import adzuna, arbeitsagentur
from minijob_sources.base import Minijob

DAHLEM = (52.4590, 13.2837)
MITTE = (52.5200, 13.4050)


def job(**overrides):
    values = dict(source="arbeitsagentur", external_id="1", title="Reinigungskraft", url="u",
                  company_name="ACME", location="Berlin", postcode="14195", lat=DAHLEM[0], lon=DAHLEM[1])
    return Minijob(**{**values, **overrides})


def test_distance_is_to_the_nearer_centre():
    assert minijobs.distance_km(*DAHLEM) == 0
    assert 8 < minijobs.distance_km(*MITTE) < 10


def test_far_jobs_are_dropped_unless_remote():
    far = dict(lat=MITTE[0], lon=MITTE[1])
    assert minijobs.build_rows([job(**far)]) == []
    assert len(minijobs.build_rows([job(**far, is_remote=True)])) == 1


def test_unknown_distance_needs_berlin_and_no_far_district():
    unknown = dict(source="indeed", lat=None, lon=None, description="Minijob")
    assert minijobs.locate(job(**unknown, location="Berlin, BE, DE")) == (True, None)
    assert minijobs.locate(job(**unknown, location="Berlin-Kreuzberg, BE, DE")) == (False, None)
    assert minijobs.locate(job(**unknown, location="Hamburg")) == (False, None)


def test_city_centre_point_without_postcode_is_not_a_distance():
    assert minijobs.locate(job(postcode=None, lat=MITTE[0], lon=MITTE[1])) == (True, None)


def test_other_sources_must_say_minijob():
    assert not minijobs.is_minijob(job(source="linkedin", title="Werkstudent"))
    assert minijobs.is_minijob(job(source="linkedin", description="auf geringfügiger Basis"))


def test_category_comes_from_the_source_else_from_the_title():
    assert minijobs.build_rows([job(category="Gastronomie")])[0]["category"] == "Gastronomie"
    assert minijobs.categorize("Aushilfe Verkauf (m/w/d)") == "Verkauf (ohne Produktspezialisierung)"
    assert minijobs.categorize("Bürokraft") == "Büro und Sekretariat"
    assert minijobs.categorize("Something else") == "Other"


def test_duplicates_across_sources_are_merged_and_fill_blanks():
    rows = minijobs.build_rows([
        job(),
        job(source="adzuna", external_id="9", company_name="acme", hourly_pay_min=15),
    ])
    assert len(rows) == 1
    assert rows[0]["source"] == "arbeitsagentur"
    assert rows[0]["sources_seen"] == ["arbeitsagentur", "adzuna"]
    assert rows[0]["hourly_pay_min"] == 15


def test_stored_job_keeps_its_identity_when_another_source_finds_it():
    stored = [{"source": "adzuna", "external_id": "9", "company_name": "ACME",
               "title": "Reinigungskraft", "sources_seen": ["adzuna"]}]
    rows, new = minijobs.merge_with_existing(stored, minijobs.build_rows([job()]))
    assert new == 0
    assert (rows[0]["source"], rows[0]["external_id"]) == ("adzuna", "9")
    assert rows[0]["sources_seen"] == ["adzuna", "arbeitsagentur"]
    assert "status" not in rows[0] and "first_seen_at" not in rows[0]


def test_arbeitsagentur_pay_is_only_hourly_pay():
    item = {"referenznummer": "r", "stellenangebotsTitel": "t"}
    hourly = arbeitsagentur.parse_job({**item, "verguetungsangabe": "STUNDENLOHN", "festgehalt": 15}, None)
    yearly = arbeitsagentur.parse_job({**item, "verguetungsangabe": "JAHRESGEHALT", "festgehalt": 30000}, None)
    assert (hourly.hourly_pay_min, hourly.hourly_pay_max) == (15, 15)
    assert yearly.hourly_pay_min is None


def test_adzuna_city_level_coordinates_are_ignored():
    item = {"id": 1, "title": "t", "redirect_url": "u", "latitude": 52.5, "longitude": 13.4,
            "location": {"area": ["Deutschland", "Berlin"], "display_name": "Berlin"}}
    assert adzuna.parse_job(item).lat is None


def test_a_failing_source_does_not_stop_the_others(monkeypatch, capsys):
    class Broken:
        SOURCE_NAME = "broken"

        def fetch(self, days):
            raise RuntimeError("https://example.com?app_key=secret")

    class Fine:
        SOURCE_NAME = "fine"

        def fetch(self, days):
            return [job()]

    monkeypatch.setattr(minijobs_main, "SOURCES", [Broken(), Fine()])

    assert len(minijobs_main.fetch_all()) == 1
    assert "secret" not in capsys.readouterr().out
