# Public homepage

The new `/` route is a public bilingual landing page. It follows the supplied homepage brief, with original art direction informed by the live desktop/mobile presentation at https://launch.joinautopilot.com/.

Implementation lives in `frontend/src/pages/Home.tsx`, `home-copy.ts` and `home.css`. It uses the existing palette, system font stack, language context, React Router, buttons, scheme-card component, source action, status and text sections. No dependency, backend API or database changes were needed.

- Hero document/card sequence and scroll-responsive paper convergence.
- Three-stage sticky product narrative on desktop; sequential interactive previews on mobile.
- Category selector, sample bookmarking/details, province landscape selector and bilingual card preview.
- FAQ answers reflect the current implementation: synthetic catalogue, manually reviewed publication boundary, no automatic ingestion, no benefit application or eligibility certification.
- Registration/login/discovery links use the existing routes; authenticated language choices persist through the existing preference endpoint.
- Public `/privacy`, `/terms` and `/contact` pages describe the development app honestly. They explicitly identify missing operator/contact and finalized public-launch policies instead of inventing them.
- Demonstrations are labelled and kept separate from the authenticated live catalogue. Preview bookmark interactions only change temporary React state and never call the bookmark API.
- Motion uses CSS, IntersectionObserver and one requestAnimationFrame per scroll update. Reduced-motion settings disable the motion while leaving content visible.

Per the user's request, **no automated tests were run for this homepage update**. The source was reviewed; the user will review the completed page. Run the existing application and open http://127.0.0.1:5173/ to review it.
