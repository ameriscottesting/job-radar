from job_radar.dedupe import dedupe


def test_same_role_in_several_cities_is_merged(make_job):
    jobs = [
        make_job(job_id="1", locations=("New York, NY",), description="short"),
        make_job(
            job_id="2",
            locations=("Remote - LATAM",),
            remote=True,
            description="the longer, fuller description",
            salary=None,
        ),
        make_job(job_id="3", locations=("New York, NY",), description="", salary="$100K"),
    ]
    [merged] = dedupe(jobs)
    assert merged.job_id == "2"  # the fullest posting is the one linked to
    assert merged.locations == ("New York, NY", "Remote - LATAM")
    assert merged.remote is True
    assert merged.salary == "$100K"  # kept from another copy


def test_titles_differing_only_in_case_and_punctuation_are_merged(make_job):
    jobs = [
        make_job(job_id="1", title="QA Engineer - Payments"),
        make_job(job_id="2", title="qa engineer, payments"),
    ]
    assert len(dedupe(jobs)) == 1


def test_same_title_at_different_companies_is_kept(make_job):
    jobs = [make_job(company="Acme"), make_job(company="Globex", job_id="2")]
    assert len(dedupe(jobs)) == 2


def test_order_is_stable_and_ties_keep_the_first(make_job):
    jobs = [
        make_job(job_id="1", title="B"),
        make_job(job_id="2", title="A"),
        make_job(job_id="3", title="B"),
    ]
    assert [j.job_id for j in dedupe(jobs)] == ["1", "2"]


def test_empty_input():
    assert dedupe([]) == []
