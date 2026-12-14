from app.lib.company_score import company_score


def test_little_data_stays_near_the_average():
    assert company_score(0, 0, 0.27) == 27
    assert company_score(1, 1, 0.27) == 34


def test_much_data_moves_the_score_to_the_company():
    assert company_score(90, 100, 0.27) == 84
    assert company_score(1, 100, 0.27) == 3
