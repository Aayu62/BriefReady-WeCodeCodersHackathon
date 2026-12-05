"""Sample client requests for demonstration, testing, and Round 2 evaluation."""

SAMPLE_REQUESTS: dict[str, dict[str, str]] = {
    "Clothing E-Commerce (WhatsApp)": {
        "domain_hint": "web_development",
        "channel": "WhatsApp Message",
        "text": (
            "I need a modern e-commerce website for my clothing brand as soon as possible. "
            "It should have all the basic features, user login, and online payments."
        ),
    },
    "Dental Clinic Landing Page (Chat)": {
        "domain_hint": "web_development",
        "channel": "WhatsApp Message",
        "text": (
            "Hi! We are opening a dental clinic in Pune next month and need a clean website "
            "with appointment booking and our clinic address on Google Maps. Keep it simple "
            "and professional, let me know your charges."
        ),
    },
    "Fintech Mobile App Redesign (Email)": {
        "domain_hint": "ui_ux_design",
        "channel": "Email",
        "text": (
            "Hey, we want to redesign our expense tracker app UI so it feels fresh and intuitive "
            "for young users. We already have the backend APIs ready. Need Figma screens for "
            "onboarding, dashboard, and analytics by end of this month."
        ),
    },
    "Event Brochure & Standees (Print Shop)": {
        "domain_hint": "print_editing",
        "channel": "Walk-in / WhatsApp",
        "text": (
            "Please print 500 event brochures and 4 roll-up standees for our college tech fest "
            "this Friday. Use good quality glossy paper and make the cover look attractive. "
            "We will send the logo tomorrow."
        ),
    },
    "B2B SaaS Multi-Paragraph Rebuild (Email)": {
        "domain_hint": "web_development",
        "channel": "Long Email Brief",
        "text": (
            "Hello team,\n\n"
            "We are rebranding our B2B logistics software (FleetPulse) and want to rebuild our "
            "marketing website from scratch. Right now our old WordPress site feels outdated and "
            "slow on mobile.\n\n"
            "The new site must include a Home page, Product Overview, Pricing page with a monthly/annual "
            "toggle, Case Studies section, and a Book a Demo form connected to HubSpot. Our marketing "
            "lead will supply all written copy and customer logos, while we need your team to create "
            "custom product illustrations.\n\n"
            "We have a hard launch deadline of 15 January 2027 ahead of our trade show. Please make "
            "sure it is SEO-friendly, fast, and easy for our team to update blog posts later. "
            "Let us know what else you need before starting."
        ),
    },
}
