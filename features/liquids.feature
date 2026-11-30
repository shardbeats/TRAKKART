# language: en
Feature: LIQUID pre-dither effects
  As a beatmaker
  I want ink-like warp, goo and caustics before the dither
  To get organic motion with the current CPU stack

  Scenario: Warp is deterministic and loop-perfect
    Given a 48x48 gradient image
    When I warp twice with progress 0.3 and once with progress 1.3
    Then the 0.3 warps match and the loop closes
