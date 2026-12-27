# 10. ShuttleOne UI/Brand & reference guide

## Brand
- Name ShuttleOne (셔틀원), repo slug shuttle-one.
- Korean tagline: 배드민턴의 모든 것, 하나로.
- English: All-in-One Badminton Platform.
- Proposed visual tokens: deep navy #101B2D, mint green #40D6A0, light canvas #F5F7FA, live red #F04452, deadline amber #F59E0B. Use darker green for text on light surfaces, validate contrast and accessibility. Pretendard or compatible Korean font; check font license. Dark theme optional, mobile-first. Original logo (shuttle silhouette/wordmark) and design assets; no claim trademark/domain is cleared.
- Navigation: 홈, 대회, LIVE, 동호회, 선수, 용품, 체육관. On small devices focus bottom nav on core (홈/대회/LIVE/동호회/더보기); all sections reachable.
- Feature naming suggestions: ShuttleOne Live / Match / Club / Gear / Court / Rank / AI. Start with practical labels, avoid promoting unimplemented features.

## Reference sites (prior research; links not independently rechecked in this revision)
| Site | URL | What to learn |
|---|---|---|
| FotMob | https://www.fotmob.com/en | information density, date navigation, score layout |
| Sofascore | https://www.sofascore.com/badminton | live detail, status/filter, player stats |
| Flashscore | https://www.flashscore.com/badminton/ | match list and date/filter organization |
| 전국배드민턴대회 | https://www.badmintongame.co.kr/ | Korean tournament data model, schedules/registration/brackets |
| BKPLAY | https://sfa.bkplay.kr/tournament/area/list.do | Korean regional filters and event metadata |
| Challonge | https://challonge.com/ | bracket behavior and stage representation |
| ShuttleDraw | https://www.shuttledraw.com/badminton-tournament-software | court scheduling and tournament ops UX |
| BWF World Tour | https://bwfworldtour.bwfbadminton.com/ | brand tone, rankings/news |
| 다나와 | https://www.danawa.com/ | product variants/offer filtering and comparison |
| PCPartPicker | https://pcpartpicker.com/ | technical specs comparison methodology |

Do not copy exact visuals, logos, markup, CSS, images, text, layout or proprietary assets; learn general patterns and build visually distinct original UI. Reference sites are not permission to collect or reuse data.

## Screen priorities and components
- Home: date/region search; upcoming registration; live matches; own next club session/next match (if joined); popular/recently viewed gear when actual data exists.
- Tournaments: card/list, calendar toggle, filters persisted in URL; detail tabs for overview/schedule/bracket/live/results.
- Live: tournament vs authorized club match clearly labeled, status & timestamps, score snapshot and event updates.
- Club: active session, RSVP/check-in, draw controls, round/court board, my match, waitlist, score confirmation, standing. Use easy touch targets for on-court input. Avoid public exposing members, private boards.
- Gear: filter by brand/model code/weight/price, compatible variants, lowest total where shipping known, price timestamps.
- Empty/error/loading/stale/unsupported/prototype states; never use fabricated data as real. Original layouts, semantic headings and labels, responsive tables, keyboard and screen-reader accessibility, sufficient color contrast.
