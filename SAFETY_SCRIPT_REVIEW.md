# UK Trades safety-script review packet

**Prepared:** 2026-09-30  
**Status:** Evidence packet for the project owner; scripts are not approved for real calls.

## Scope

This compares the fixed text in `app/safety_triage.py` with current public UK safety guidance. It does not change the scripts, decide clinical triage, replace the human review required by `ARCHITECTURE.md` clause 8.5, or authorize real calls.

## Current fixed text and questions for owner review

| Script ID | Current fixed text | Guidance comparison | Owner decision needed |
|---|---|---|---|
| `gas_emergency` | “National Gas Emergency: 0800 111 999. Do not operate electrical switches.” | National Gas and Cadent identify 0800 111 999 and warn against electrical switches/flames. National Gas also says stop appliances, open doors/windows, leave the property, and do not return until advised. HSE says open doors/windows and shut off the gas at the meter only if known. | Does the fixed line give enough immediate action? Decide whether it should explicitly tell the caller to leave, avoid switches/flames, and wait outside; decide whether any meter instruction is appropriate for callers who may not know the valve location. |
| `carbon_monoxide` | “National Gas Emergency: 0800 111 999. Evacuate.” | National Gas says stop and switch off appliances, open doors/windows, evacuate, call 0800 111 999, and do not re-enter until advised. NHS guidance distinguishes suspected exposure symptoms from severe symptoms requiring 999/A&E. HSE gives gas-emergency and appliance instructions for suspected CO spillage. | Does “Evacuate” clearly mean leave now and stay out? Decide whether a fixed script needs a symptoms/medical escalation branch; avoid asking the voice agent to diagnose symptoms. |
| `electrical_hazard` | “Do not touch. Isolate at consumer unit if safe.” | Electrical Safety First says switch off at the consumer unit only if safe, keep away from exposed wiring, and seek a registered electrician where the consumer unit has water or there is arcing/overheating. UK fire guidance says get out and call 999 if there is a fire. | Define what “Do not touch” refers to. Confirm the “if safe” qualification stays attached to isolation. Decide whether visible smoke/fire or unexplained burning requires an explicit leave-and-999 branch. |
| `water_electrical` | “Do not touch. Isolate at consumer unit if safe.” | Electrical Safety First says to switch off the supply only if safe, avoid exposed wiring, and seek professional advice for water inside the consumer unit or arcing/overheating. | Confirm this fixed line is limited to water near electrics and does not prompt someone to cross water or approach a wet consumer unit. Decide the escalation wording for those cases. |
| `flooding` | “Locate stopcock if known.” | The Met Office says a burst-pipe response includes turning off the incoming water at the stop tap and notes the stop tap is usually inside or near the property boundary. GOV.UK says locations vary by property. | Decide whether “locate” should instead say to turn it off when safely accessible, and what to tell a caller who does not know its location. Keep the instruction distinct from external floodwater, where the source guidance may differ. |
| `lockout_vulnerability` | No fixed script; the backend returns emergency status without a script ID. | The architecture requires immediate escalation for a child, vulnerable adult, or medical need inside, but this code path has no spoken fixed text. | Approve the exact escalation phrase and destination/process, or confirm that the owner callback/escalation path is the intended response. |

## Sources checked

- National Gas, [Emergency contacts and carbon-monoxide advice](https://www.nationalgas.com/en/node/256)
- Cadent, [What to do if you smell gas](https://cadentgas.com/contactus/frequently-asked-questions?category=emergency)
- HSE, [Carbon-monoxide awareness](https://www.hse.gov.uk/gas/domestic/co.htm)
- NHS, [Carbon-monoxide poisoning](https://www.nhs.uk/conditions/carbon-monoxide-poisoning/)
- Electrical Safety First, [Electrical safety after a flood](https://www.electricalsafetyfirst.org.uk/safety-advice/home-and-people/house-maintenance/electrical-safety-after-a-flood/)
- Met Office, [Frozen or burst pipes](https://weather.metoffice.gov.uk/warnings-and-advice/seasonal-advice/your-home/frozen-or-burst-pipes)
- GOV.UK, [Fire safety in the home](https://www.gov.uk/government/publications/make-your-home-safe-from-fire/fire-safety-in-the-home-accessible-version)

## Review record

The wording above is copied from the local fixed-script table for comparison. Gaps and questions are flagged for the human owner; no proposed replacement text is included. The owner must record acceptance or provide revised wording and re-review it against the linked guidance before any real call.
