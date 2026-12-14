import pytest

from app.lib.company_names import company_key, company_site


@pytest.mark.parametrize(
    'spelling',
    ['Acme', 'ACME, Inc.', 'acme ltda', 'Acme (vaga sigilosa)', 'Ácme S.A.'],
)
def test_spellings_of_one_company_share_a_key(spelling):
    assert company_key(spelling) == 'acme'


def test_words_that_tell_companies_apart_are_kept():
    assert company_key('Kraken') != company_key('Kraken Technologies')
    assert company_key('Sierra') != company_key('Sierra Studio')


@pytest.mark.parametrize(
    'text', ['Confidential', 'Unknown (recruiter)', 'Empresa Confidencial']
)
def test_text_that_names_no_company_has_no_key(text):
    assert company_key(text) is None


def test_a_shared_host_is_told_apart_by_its_path():
    one = company_site('https://www.linkedin.com/company/one')
    two = company_site('https://linkedin.com/company/two')
    assert one != two
    assert company_site('https://www.acme.com/jobs') == 'acme.com'
