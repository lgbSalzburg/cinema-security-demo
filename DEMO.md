# Three-minute demonstration

1. Explain the business rule: up to 15 seats may be held without a deposit. Open the presenter dashboard and choose **Insecure mode**, confirming the reset.
2. Select Customer A and open Cinema 1. Use **Reserve 15 available seats** eight times. The hall is now full.
3. Use the presentation switch to open the dashboard. Show 120 unpaid seats, €1,440 in temporarily blocked ticket value, and €0 received. Switch to Customer B and show that no seats remain. This is not a claim of actual loss.
4. Choose **Secure mode** and confirm the reset. As Customer A reserve 15 seats, then attempt another 15. The simulated checkout requests a €90 deposit; cancel it.
5. Switch to Customer B and show that the remaining seats can still be booked. Advance the clock by five minutes to release secure unpaid holds.
6. Open Compare policies: the secure rule considers cumulative unpaid seats across screenings; the insecure rule evaluates each request in isolation.

If the demonstration is interrupted, use Reset demonstration and select the intended mode and customer. Refresh the page to update seat state. Restart `python app.py` if the server stops.
