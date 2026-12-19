# Natural usage pilot

Use an isolated PostgreSQL database via DATABASE_URL and the normal app entry point. No research steps are added to the quiz. Invitations are private and bind to one profile. Team rehearsals are excluded from participant reports.

Before sharing a link, explain what is collected and get permission. Suggested invitation text

> This optional study records quiz responses, interactions with products and scent ratings under a profile ID. Collection ends 14 days after we create your link. We retain study records after that window for analysis. Your first rating is kept for evaluation even if you edit it. Contact the team with your invitation to withdraw your study records. Your regular library stays intact.

Set a deletion date and contact for participants before distributing invitations. Keep the links and reports private. The commands below use an example host. Replace it with the actual HTTPS origin. Use a fresh file name for each invitation batch.

    python -m tools.reports.pilot_report invite --base https://your.host --count 2 --name rehearsal --team
    python -m tools.reports.pilot_report report --team
    python -m tools.reports.pilot_report invite --base https://your.host --count 50 --name cohort
    python -m tools.reports.pilot_report report
    python -m tools.reports.pilot_report withdraw

Files go to private_exports. Share one link per consenting person. Withdrawal prompts privately for the invitation, deletes that member and associated study data, and leaves regular account data alone. Regenerate reports and dispose of outdated exports separately.

Use the first observed rating for each participant and product. Compare models on the same observations with available predictions. Report the number of participants and ratings alongside errors. People choose which products to rate and may have seen the suggested match. This measures agreement in natural use and cannot establish blind accuracy or the causal effect of showing a recommendation.
