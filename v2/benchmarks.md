# Benchmarks — v2 (اتحقق منها 14 ديسمبر 2026)

## براندات المنتج نفسه (كتب/فيديوهات مخصصة للأطفال)
| البراند | العرض | السعر | رحلة الطلب | المصدر |
|---|---|---|---|---|
| Wonderbly (إنجلترا) | كتاب مطبوع باسم الطفل وشكله | ‏£24.99 لكتاب (قائمة من غير تاريخ)، ومراجعات أبريل 2026 بتشتكي إن الإجمالي بيوصل £52 بالإضافات | يختار الاسم والشكل ← معاينة ← إضافات ← دفع | [NotOnTheHighStreet](https://www.NotOnTheHighStreet.com/wonderbly/product/kingdom-of-you-from-lost-my-name)، [Trustpilot](https://www.trustpilot.com/review/wonderbly.com?page=3) (84 ألف مراجعة) |
| Hooray Heroes (سلوفينيا/أمريكا) | كتاب مخصص (اسم + شكل + محتوى) + إهداء ببلاش | من ‎$24.99 لحد ‎$49.99 حسب الكتاب والغلاف | خطوات قليلة ← **معاينة الكتاب كله قبل الدفع** ← طباعة بعد الطلب ← أسرع توصيل 5 أيام شغل. وعندهم مطبوعات مجانية كعينة | [hoorayheroes.com](https://hoorayheroes.com/personalized-book/hooray-chloe-you-did-it)، [how books are created](https://hoorayheroes.com/how-are-our-books-created) |
| Portable North Pole (كندا) | **فيديو** مخصص من بابا نويل | نسخة مجانية بسيطة + فيديو بريميوم ≈ ‎$4–7، وباس سنوي ≈ ‎$10–16 (مصادر قديمة، «تقدير») | فيديو مجاني كطُعم ← ترقية مدفوعة | [USFamilyGuide](https://www.usfamilyguide.com/review.php?id=17543)، [GeekMom 2017](https://geekmom.com/2017/12/portable-north-pole-custom-videos-from-santa-geekmom-discount) |
| Hekayati (الإمارات) / Milasna (الإمارات) / Joozoori | كتب عربي مخصصة (اسم، شخصية، إهداء، لهجة) | مش متاح في المصادر | — | [Entrepreneur ME](https://www.entrepreneur.com/en-ae/entrepreneurs/startup-spotlight-uae-based-hekayati-is-enabling-greater/468755)، [Arab News](https://arabnews.com/node/2352681)، [Dubai Design Week](https://www.dubaidesignweek.ae/marketplace/2021/milasna) |
| بيّاعين خمسات (عربي) | قصة PDF باسم الطفل بالذكاء الاصطناعي | ‎$5 لحد ‎$30 | خدمة فريلانس | [Khamsat](https://khamsat.com/designing/kids-book-design/4326040) |

**الدروس لينا:** (1) الكل بيبيع بـ **معاينة قبل الدفع** أو عينة مجانية ⇒ v2 يعرض «أول مشهد باسم طفلك ببلاش» في الرد على الرسايل (تكلفته صورة واحدة من حصة CF). (2) سعرنا 499 ج (≈ 250 ج بخصم أول 20) أرخص بكتير من البراندات الأجنبية وأغلى من خمسات، والفيديو هو اللي بيفرّقنا. (3) محدش من البراندات الناجحة بيبيع بالكتالوج في المحتوى؛ الإعلان بيبين فرحة الطفل.

## أداء الريلز (أرقام السوق)
| المعيار | الرقم | المصدر | ملاحظة |
|---|---|---|---|
| تفاعل الريلز (عام) | 0.52٪ (Socialinsider، 35 مليون بوست) / 1.23٪ (Metricool) | [InfluencerMarketingHub](https://influencermarketinghub.com/Instagram-reels-stats) | المنهجيتين مختلفتين |
| تفاعل الحسابات < 5 آلاف متابع | ‏3.79٪ | [DemandSage](https://www.demandsage.com/instagram-reel-statistics/?tp=1) | ده هدفنا الواقعي |
| الاحتفاظ بعد 3 ثواني | 20–40٪ عادي، 50–70٪ لأحسن 10٪ | [dev.to hook engineering](https://dev.to/bulkdl/hook-engineering-the-science-of-the-first-3-seconds-in-short-form-video-2026-2jp9)، [Varos](https://varos.com/glossary/video-hook-rate) | مدونات، «تقدير» |
| Hook rate لإعلانات Meta | ≈ 28٪ متوسط | [Coinis](https://coinis.com/glossary/hook-rate) | إعلانات مش أورجانيك |
| Short-form engagement 2026 | جدول | [Metricool 2026](https://metricool.com/short-video-social-media-engagement-benchmarks-2026/) | — |

**الطول والإيقاع:** مالقيتش مصدر موثوق برقم «أحسن طول». قرار 20–30 ث مبني على قرار محمد وعلى إن الإكمال بيفرق في التوزيع («تقدير»).
**مواعيد النشر:** عندنا تجربة شغالة (13:00 ضد 21:00 القاهرة)؛ ماناخدش رقم عام.

## الـ checklist المحسوب بالكود
موجود في `tools/score.py` (10 بنود): الطول، الهوك، الشخصيات الثابتة، النهاية المفتوحة، موقف الأهل، الإيقاع، الكابشن، كروت المؤثرات، دعوة واحدة، والبنود الممنوعة (= 0). الحد الأدنى 8.5، والدرجة النهائية 60٪ قواعد + 40٪ حكم Gemini.

## أهداف الأداء المرتبطة بالـ benchmark (للحساب بتاعنا)
- الاحتفاظ بعد 3 ث ≥ 40٪ (مش متاح من الـ API، بنستخدم متوسط وقت المشاهدة ÷ الطول بداله).
- (حفظ + مشاركة) ÷ reach ≥ 1٪ («تقدير»).
- تفاعل ≥ 3.79٪ من reach (benchmark الحسابات الصغيرة).
- لكل 1,000 مشاهدة: ≥ 3 متابعين و≥ 1 رسالة («تقدير»، دلوقتي 0 من 1,078).
