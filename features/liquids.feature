# language: en
Feature: LIQUID pre-dither effects
  As a beatmaker
  I want ink-like warp, goo and caustics before the dither
  To get organic motion with the current CPU stack

  Scenario: Warp is deterministic and loop-perfect
    Given a 48x48 gradient image
    When I warp twice with progress 0.3 and once with progress 1.3
    Then the 0.3 warps match and the loop closes

  Scenario: Goo is deterministic and off is identity
    Given a 48x48 gradient image
    When I goo twice with amount 0.6 and once with amount 0
    Then the 0.6 goos match and amount 0 is the input

  Scenario: Caustic is deterministic and flat stays flat
    Given a 48x48 gradient image
    When I caustic twice with amount 0.6 and once on flat gray
    Then the 0.6 caustics match and flat gray barely moves

  Scenario: Mix is deterministic and adds no color
    Given a 48x48 gradient image
    When I mix twice with the Water+Oil recipe and once with amount 0
    Then the mixes match, amount 0 is the input, and gray stays gray

  Scenario: Liquid timeline closes the loop
    Given a 48x48 gradient image
    When I map progress with default, speed 3 and pingpong flow
    Then defaults match the raw progress and all variants loop

  Scenario: Liquid hold freezes the joint
    Given a 48x48 gradient image
    When I render 4 frames with hold 1s at 2fps
    Then I get 6 frames and the tail matches the head

  Scenario: Oil refracts instead of lifting
    Given a 48x48 gradient image
    When I render the Water+Oil still with lens and with zero bend
    Then lens differs from no-bend inside the mask and gray stays gray
