# User guide · 1.0.0

## First launch

Follow [installation](INSTALL.md). **System setup** reopens the wizard. Check the local server and journey storage, select an assistant and review the simulation rules. Completing the wizard saves the choice in this browser. The top navigation highlights your current section. Use the status bar and **Check again** to investigate connection issues. Local rules can plan journeys with Ollama offline.

## Plan and save

1. In **Dashboard**, type “Delhi to Jaipur tomorrow evening in 3A budget 1800” in the assistant. Try “for two passengers” as a follow-up. Respond to prompts for missing details. **New chat** clears context and retains the form. Do not send personal or financial information.
2. Review the origin, destination, boarding date, class and party size of one to four. Search with station names or codes. Enter a five-digit number if known. Use **Compare sample trains** to filter fictional services and try another departure. Only a selected sample service calculates its own origin date.
3. Verify when the train leaves its originating station. If it starts before your boarding date, enter the earlier date. The countdown uses the day before that start in IST. For a train starting on 15 July and boarding on 16 July, the opening is 14 July at 10 AM for 3A, 2A and CC, or 11 AM for SL. First AC has no Tatkal opening. Confirm current rules, service times and eligibility on IRCTC.
4. Save the journey. **Schedule** lists saved trips and openings. Refresh, load a trip to review it or remove an obsolete trip. Saving a changed draft creates another entry. Remove old entries to avoid duplicate reminders.

## Prepare passengers and reminders

In **Prepare**, create a unique passphrase of at least 12 characters and confirm it. Never reuse a railway password. Unlock the same vault in the same browser profile. Add passengers with name, age, gender and berth preference. Edit or delete entries as needed. Select the travellers for the saved journey and complete both checklist items. Lock after use. There is no passphrase reset.

Enable desktop alerts in **Schedule** and allow notifications in the browser. Keep one dashboard tab open and the computer awake. Reminders are scheduled 15, 5 and 1 minute before opening. Browser and operating system settings affect delivery. Check notification history and the activity log. A ready checklist or expired countdown gives no assurance of seats.

For a real reservation use the official IRCTC link. Verify details and handle sign-in, CAPTCHA, OTP, passenger entry and payment yourself. The dashboard does not perform those actions.

## Practise a simulated booking

1. Go to **Agent** and select **Use example** or **Use journey above**. Choose a supported sample route and class. Enable enough fictional test profiles and save them. The simulator picks aliases in order. These profiles are separate from the real passenger vault.
2. Set a party budget in test credits and a preference. Fastest, cheapest and departure preferences affect score weights. An explicit sample number gets priority within budget. No trains or fares shown here represent live availability.
3. Choose normal service or a failure scenario. Start the agent. Follow the execution plan, scores, decisions, stage images and log. The simulator skips full and over-budget services and can recover from a lost seat hold. If no option fits, change the request and try again.
4. At review, verify the journey, aliases and total. Confirm within two minutes only if correct. This issues a simulated PNR on success. No money moves. Declined payments are never retried. **Stop Agent** stops at a checkpoint. **Emergency stop** also cancels the active browser task. Neither reverses a confirmed simulation.
5. Review booking history and totals. For another trial use a different date, route or test party. Duplicate reservations for a test alias on the same route and day are blocked even on alternatives.

## Manage memory

Chat context ends on reload. Saved journeys and simulated reports persist. **Clear agent memory** is available while idle. It deletes saved journeys, simulation history, tickets, screenshots, seat counts and duplicate protection records. It also resets the current browser's preferences, test aliases and reminders. The passenger vault remains encrypted and separate. Review the confirmation carefully. Back up private data before upgrading. See [security](SECURITY.md) and [troubleshooting](TROUBLESHOOTING.md).
