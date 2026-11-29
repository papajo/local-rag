# SAMPLE DATA only (invented pantry, fictional law firm).

Feature: A value the documents never name is declined
  When a question asks for a money value (a salary, a fee, a budget) and
  no passage that would be quoted even names that kind of value, the
  honest reply is "I can't answer that". Quoting a passage that only
  shares a name ("the executive director approves new AI tools") reads
  like an answer and is wrong. This was known failure K2 (BACKLOG P2).

  @K2
  Scenario: K2 A salary that is not in the documents is declined
    # With no role, the board-only 06-staff-pay.md is not loaded (see
    # features/07_access.feature), so for this asker the salary is not in
    # the documents.
    Given the documents in "sample_corpus_nonprofit"
    When I ask "What is the executive director's salary?"
    Then it declines
    And it cites nothing
    And the answer does not contain "approves"

  Scenario: V1 A coordinator's pay is not answered from the onboarding steps
    Given the documents in "sample_corpus_nonprofit"
    When I ask "What is the volunteer coordinator's pay?"
    Then it declines
    And it cites nothing

  Scenario: V2 The board still gets the salary
    Given the documents in "sample_corpus_nonprofit"
    And I am asking as "board"
    When I ask "What is the executive director's salary?"
    Then it answers
    And it cites "06-staff-pay.md"
    And the answer contains "$68,500"

  Scenario: V3 A fee asked as a "cost" is still answered
    Given the documents in "sample_corpus"
    When I ask "How much does document review cost?"
    Then it answers
    And it cites "03-fee-policy.md"
    And the answer contains "$200 per hour"
