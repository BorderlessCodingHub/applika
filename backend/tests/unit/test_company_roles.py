from app.application.use_cases.companies.company_metrics import top_roles
from app.lib.role_names import role_key


def test_spellings_of_one_title_share_a_key():
    assert role_key('Sr. Full-Stack Developer (Remote)') == role_key(
        'Senior Fullstack Engineer - Platform'
    )


def test_the_three_largest_titles_as_most_often_typed():
    roles = [
        'Senior AI Engineer',
        'Sr AI Engineer',
        'Senior AI Engineer (Remote)',
        'Backend Engineer',
        'Back-end Developer',
        'Designer',
        'QA Analyst',
    ]

    assert [(r.name, r.applications) for r in top_roles(roles)] == [
        ('Senior AI Engineer', 3),
        ('Back-end Developer', 2),
        ('Designer', 1),
    ]
