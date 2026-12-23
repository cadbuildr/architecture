"""Four passenger elevators in two facing rows over eight floors, with their
code checks."""

from cadbuildr.foundation import show

from cadbuildr.architecture.elevators import Bank, BankLayout, ElevatorSpec

spec = ElevatorSpec()
bank = Bank(BankLayout(cars=4, spec=spec), stops=[i * 3500.0 for i in range(8)], name="low rise")
for row in bank.elevator.check():
    print("ok  " if row["ok"] else "FAIL", row["rule"], row["value"], row["op"], row["limit"])
show(bank.assembly())
