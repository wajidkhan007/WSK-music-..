# WSK MUSIC (Python only: Flask + SQLite)
pip install -r requirements.txt ; cp .env.example .env ; python app.py  ->  http://localhost:5000
Android: Termux me `pkg install python`, ya PC par chala kar phone se http://PC-IP:5000 kholo.
Admin: menu me "Admin Panel" -> password `wsk@1010` (.env me ADMIN_PASSWORD badal sakte ho).
Recommendations: iTunes Search API (free public data, 30s previews). Aapke likes/history ke artists se auto suggestions.
Deploy: gunicorn -b 0.0.0.0:$PORT app:app

## Final: Admin se sab kuch
- Admin -> API Management: link ya key paste karo, app khud pehchanta hai (YouTube/Jamendo/Audius). Anjaan API: Custom mapping.
- Priority, categories, daily limit, on/off, test, error logs.
- Admin -> Customize app: naam, tagline, rang, gradient, banner, layout, categories, sections ka order/naam. Reset button.
- System check: songs na chalen to pehle ye dabao.

## Multi-key auto switch + background play
- Ek hi provider (YouTube/Jamendo) ki kitni bhi keys Admin -> API Management me add karo. Priority number chhota = pehle use hogi.
- Key ki daily limit (lim) poori ho, ya Google "quotaExceeded" de, ya key galat ho -> app apne aap agli key par switch ho jati hai. Admin me status + Reset button.
- Saari keys khatam ho to baaki APIs (Audius/Jamendo/Custom) se gaane aate hain.
- Background: YouTube embed phone me background me pause hota hai (YouTube policy). App ab same gaane ka non-YouTube full audio dhundh kar background me chalata hai; Audius/Jamendo/local/custom gaane normal background me chalte hain.

## Audius (zyada Indian gaane)
- Audius ke kai hosts me failover; Hindi/Punjabi/Haryanvi rows me extra search terms (bollywood, bhangra, desi, haryana...) se zyada local gaane.
- Search me "Aur dikhao" button: 20-20 karke aur gaane (Audius pagination).

## Mewati / Haryanvi / Punjabi
- Naya "Mewati" category. Regional categories YouTube par "Music" filter ke bina, kai queries (latest/dj/hit) se search hoti hain.
- Search results DB me cache hote hain (24h) -> restart par bhi YouTube quota bachta hai. Admin me koi API badalne par cache saaf ho jata hai.

## Admin personal + Spotify
- Admin -> "Password badlo": password yahin se badlo (8+ akshar). Badalne ke baad .env ka ADMIN_PASSWORD nahi chalta; 5 galat try par 10 min lock.
- Admin -> Spotify: playlist/album/track link paste karo -> home me "Spotify Playlists" me dikhegi; tap karne par Spotify player khulta hai (andar ▶ dabana padta hai).
- Audius links ab /api/au/<id> hain (host badle to bhi chalte hain), aur kam gaane milne par Audius playlists ke gaane bhi aate hain.
