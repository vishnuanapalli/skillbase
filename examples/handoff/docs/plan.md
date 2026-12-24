# Larder: plan

A made-up project. It exists so the handoff skill has a state file to check.

## 1. What it is
A command-line pantry list for one person, Dana. It reads a file of food and dates and prints
what to use first.

## 2. How dates work
- The file holds dates as year-month-day.
- The screen shows them the way Dana writes them, "24 Dec".
- Food with no date is shown last, never hidden.

## 3. Steps
1. Read the pantry file.
2. Sort it: soonest first, undated last.
3. Print it.
4. A shopping list of what has run out.
5. One page on how to run it.
