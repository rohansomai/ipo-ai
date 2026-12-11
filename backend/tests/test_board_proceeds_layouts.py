from analysis import offer, risk_extra

PAD = ["cover"] * 25


def _board(sentence):
    return risk_extra.board(PAD + [f"Our Board of Directors\n{sentence}\nMore text."])


def test_board_with_the_chairman_named_independent_and_an_including_group_adds_up():
    b = _board("Our Board has seven Directors comprising our Chairman and Non-Executive Independent Director, Managing Director and Chief Executive Officer, "
               "one Executive Director, four other Non-Executive Directors including two Non-Executive Independent Directors.")
    assert (b["status"], b["total"], b["independent"]) == ("read", 7, 3)


def test_that_layout_is_left_unread_when_the_parts_do_not_add_up():
    b = _board("Our Board has eight Directors comprising our Chairman and Non-Executive Independent Director, Managing Director and Chief Executive Officer, "
               "one Executive Director, four other Non-Executive Directors including two Non-Executive Independent Directors.")
    assert b["status"] == "unread"


def test_board_listed_as_numbered_roles_is_counted_when_it_adds_to_the_board():
    b = _board("Our Board comprises of One Managing Director, One Joint Managing Director, One Executive Women Director and Three Independent Director.")
    assert (b["status"], b["total"], b["independent"]) == ("read", 6, 3)


def test_a_non_independent_director_is_not_counted_as_independent():
    b = _board("Board comprises of 10 directors which includes Chairman and Managing Director, 3 Whole-Time Director, 5 non-executive independent directors "
               "and 1 non-executive non-independent directors.")
    assert (b["status"], b["total"], b["independent"]) == ("read", 10, 5)


TABLE = ("OBJECTS OF THE OFFER\nThe Fresh Issue\nOur Company proposes to utilise the Net Proceeds.\n"
         "S. No. Particulars Amount to be funded from the Net Proceeds Estimated deployment of the Net Proceeds in Fiscal 2027\n"
         "1. {row} [●] [●]\nThe fund requirements are based on management estimates.\n")


def _proceeds(row):
    pages = PAD + ["pad " * 40, TABLE.format(row=row)]
    return offer.single_object(pages, 26)


def test_a_single_object_lender_issue_is_read_as_one_specific_object():
    r = _proceeds("Augmenting our capital base to meet future business requirements of our Company towards onward lending")
    assert r["colour"] == "Green" and "One object" in r["value_text"] and r["evidence"][0]["page"] == 27


def test_a_single_object_that_repays_insiders_or_buys_unidentified_targets_is_not_green():
    assert _proceeds("Repayment of loans taken from our Promoter and related parties of our Company")["colour"] == "Red"
    assert _proceeds("Funding unidentified inorganic acquisitions and strategic initiatives of our Company")["colour"] == "Amber"


def test_general_corporate_purposes_or_two_rows_stay_unread():
    assert _proceeds("General corporate purposes of our Company towards operations") is None
    pages = PAD + ["pad " * 40, TABLE.format(row="Repayment of borrowings availed by our Company from banks [●] [●] 2. Funding working capital needs of the Company")]
    assert offer.single_object(pages, 26) is None
