// Language switch (English / Kiswahili / Français / العربية / Português). English is read
// from the page markup; only translated strings live here. Add data-i18n="key" to any
// element to translate it. Arabic renders right-to-left automatically.
(function () {
  var DICTS = {
    sw: {
      'skip': 'Ruka hadi maudhui',
      'nav.marketplace': 'Soko', 'nav.categories': 'Kategoria', 'nav.sell': 'Uza kwenye NEYZAJ', 'nav.about': 'Kuhusu sisi',
      'auth.login': 'Ingia', 'auth.signup': 'Fungua akaunti',
      'hero.t1': 'Unda. Uza.', 'hero.t2': 'Pata kipato. Popote.',
      'hero.sub': 'NEYZAJ GLOBAL ni soko ambapo wabunifu huuza vitabu pepe, violezo, kozi na miundo, na wanunuzi hupakua bidhaa mara tu wanapolipa.',
      'search.label': 'Tafuta bidhaa', 'search.ph': 'Tafuta vitabu pepe, violezo, kozi', 'search.btn': 'Tafuta',
      'cta.sell': 'Anza kuuza', 'cta.browse': 'Tazama bidhaa zote',
      'cat.title': 'Pata unachohitaji kujifunza, kupanga au kujenga',
      'cat.sub': 'Gundua bidhaa za kidijitali zilizo tayari kutumika, zilizotengenezwa na wabunifu duniani kote.',
      'cat.ebooks.t': 'Vitabu pepe', 'cat.ebooks.d': 'Miongozo na vitabu vya mazoezi unavyoweza kusoma kwenye kifaa chochote.',
      'cat.templates.t': 'Violezo', 'cat.templates.d': 'Nyaraka, majedwali na mawasilisho yaliyo tayari.',
      'cat.courses.t': 'Kozi', 'cat.courses.d': 'Masomo kutoka kwa watu wanaofanya kazi hiyo.',
      'cat.planners.t': 'Vipangaji', 'cat.planners.d': 'Vipangaji vya kuchapisha na vya kidijitali kwa kazi na maisha.',
      'cat.designs.t': 'Miundo', 'cat.designs.d': 'Nembo, michoro, mifano ya muundo na rasilimali za ubunifu.',
      'cat.physical.t': 'Bidhaa za kawaida', 'cat.physical.d': 'Bidhaa zinazotumwa moja kwa moja kwa wanunuzi zikiwa na ufuatiliaji.',
      'sell.kicker': 'Jinsi uuzaji unavyofanya kazi',
      'sell.t1': 'Geuza ujuzi wako kuwa', 'sell.t2': 'kipato cha uhakika.',
      'sell.body': 'Fungua duka, pakia bidhaa zako na uuze kwa wanunuzi duniani kote. NEYZAJ GLOBAL inachukua asilimia 15 ya kila mauzo. Wewe unabaki na asilimia 85.',
      'sell.cta': 'Fungua duka lako',
      'step1.t': 'Jisajili kama muuzaji', 'step1.d': 'Fungua akaunti na weka wasifu wa duka lako kwa dakika chache.',
      'step2.t': 'Pakia bidhaa yako', 'step2.d': 'Ongeza faili, bei na maelezo. Timu yetu hukagua kila bidhaa kabla ya kuonekana.',
      'step3.t': 'Lipwa inapouzwa', 'step3.d': 'Wanunuzi hupokea faili zao moja kwa moja. Unafuatilia oda na mapato kwenye dashibodi yako ya muuzaji.',
      'trust.title': 'Nunua kwa uhakika',
      'trust.t1.t': 'Upakuaji wa papo hapo', 'trust.t1.d': 'Faili zako ziko tayari mara tu malipo yako yanapokamilika.',
      'trust.t2.t': 'Malipo salama', 'trust.t2.d': 'Malipo hufanyika kupitia watoa huduma za malipo wanaoaminika, si kwenye kurasa zetu.',
      'trust.t3.t': 'Bidhaa zilizokaguliwa', 'trust.t3.d': 'Kila bidhaa hukaguliwa na timu yetu kabla wanunuzi hawajaiona.',
      'trust.t4.t': 'Maktaba yako daima', 'trust.t4.d': 'Pata kila ununuzi kwenye akaunti yako na upakue tena wakati wowote.',
      'faq.title': 'Maswali na majibu',
      'faq.q1.q': 'Ninawezaje kununua bidhaa?', 'faq.q1.a': 'Chagua bidhaa, iweke kwenye kikapu kisha ulipie. Unahitaji akaunti ya NEYZAJ ili ununuzi wako uhifadhiwe kwenye maktaba yako.',
      'faq.q2.q': 'Nitapataje faili zangu?', 'faq.q2.a': 'Unaweza kuzipakua mara tu malipo yako yanapothibitishwa. Pia zinabaki kwenye akaunti yako, hivyo unaweza kuzipakua tena wakati wowote.',
      'faq.q3.q': 'Ninaweza kuuza nini?', 'faq.q3.a': 'Bidhaa za kidijitali pekee: vitabu pepe, PDF, violezo, kozi, vipangaji, miundo na vipakuliwa vingine.',
      'faq.q4.q': 'NEYZAJ GLOBAL inawatoza wauzaji kiasi gani?', 'faq.q4.a': 'Tunachukua asilimia 15 ya kila mauzo na wewe unabaki na asilimia 85.',
      'faq.q5.q': 'Nitaonaje mapato yangu?', 'faq.q5.a': 'Dashibodi yako ya muuzaji inaonyesha bidhaa, oda, mauzo na mapato yako mahali pamoja.',
      'faq.q6.q': 'Nani hukagua bidhaa?', 'faq.q6.a': 'Timu yetu hukagua kila bidhaa kabla ya kuonekana, ili wanunuzi waone bidhaa zinazokidhi viwango vyetu tu.',
      'news.title': 'Pata bidhaa mpya kwenye barua pepe yako',
      'news.body': 'Barua pepe za mara kwa mara kuhusu wauzaji na bidhaa mpya. Unaweza kujiondoa wakati wowote.',
      'news.label': 'Anwani ya barua pepe', 'news.btn': 'Jiunge',
      'news.ok': 'Asante! Umejiunga.', 'news.invalid': 'Weka anwani sahihi ya barua pepe.', 'news.fail': 'Kuna tatizo. Jaribu tena.',
      'final.title': 'Uko tayari kununua bidhaa yako ya kwanza au kuuza yako?', 'final.browse': 'Tazama bidhaa',
      'tagline': 'Unda. Uza. Pata kipato. Popote.',
      'f.market': 'Soko', 'f.all': 'Bidhaa zote', 'f.account': 'Akaunti yangu',
      'f.sellers': 'Wauzaji', 'f.become': 'Kuwa muuzaji', 'f.dash': 'Dashibodi ya muuzaji', 'f.how': 'Jinsi uuzaji unavyofanya kazi',
      'f.company': 'Kampuni', 'f.contact': 'Wasiliana nasi', 'f.terms': 'Masharti', 'f.privacy': 'Faragha',
      'f.rights': '© 2026 NEYZAJ GLOBAL. Haki zote zimehifadhiwa.',
      'maint.alert': 'NEYZAJ GLOBAL inaingia kwenye matengenezo. Ukurasa huu utapakiwa upya hivi karibuni.'
    },
    fr: {
      'skip': 'Aller au contenu',
      'nav.marketplace': 'Marché', 'nav.categories': 'Catégories', 'nav.sell': 'Vendre sur NEYZAJ', 'nav.about': 'À propos',
      'auth.login': 'Connexion', 'auth.signup': 'Créer un compte',
      'hero.t1': 'Créez. Vendez.', 'hero.t2': 'Gagnez. Partout.',
      'hero.sub': "NEYZAJ GLOBAL est la plateforme où créateurs et vendeurs proposent des produits numériques et physiques, avec téléchargement instantané pour le numérique et suivi clair des commandes pour le physique.",
      'search.label': 'Rechercher des produits', 'search.ph': 'Rechercher eBooks, modèles, produits physiques...', 'search.btn': 'Rechercher',
      'cta.sell': 'Commencer à vendre', 'cta.browse': 'Parcourir tous les produits',
      'cat.title': 'Trouvez des produits numériques et physiques au même endroit',
      'cat.sub': 'Parcourez des ressources numériques à télécharger instantanément ainsi que des produits physiques expédiés aux acheteurs.',
      'cat.ebooks.t': 'eBooks et guides', 'cat.ebooks.d': "Guides numériques, cahiers d'exercices et éditions à lire en ligne.",
      'cat.templates.t': 'Modèles', 'cat.templates.d': "Documents, feuilles de calcul et présentations prêts à l'emploi.",
      'cat.courses.t': 'Cours', 'cat.courses.d': "Leçons pratiques et ressources d'apprentissage numériques.",
      'cat.planners.t': 'Agendas', 'cat.planners.d': 'Agendas numériques et imprimables pour le travail et la vie quotidienne.',
      'cat.designs.t': 'Designs et ressources graphiques', 'cat.designs.d': 'Logos, illustrations, maquettes et ressources créatives.',
      'cat.physical.t': 'Produits physiques et du quotidien', 'cat.physical.d': 'Produits expédiés directement aux acheteurs avec suivi.',
      'sell.kicker': 'Comment fonctionne la vente',
      'sell.t1': 'Transformez ce que vous savez faire en', 'sell.t2': 'revenu clair.',
      'sell.body': "Ouvrez une boutique, publiez des produits numériques ou physiques et vendez à des acheteurs partout dans le monde. NEYZAJ GLOBAL prélève 15% de chaque vente. Vous gardez 85%.",
      'sell.cta': 'Ouvrir votre boutique',
      'step1.t': 'Inscrivez-vous comme vendeur', 'step1.d': 'Créez votre compte et configurez le profil de votre boutique en quelques minutes.',
      'step2.t': 'Publiez votre produit', 'step2.d': 'Ajoutez des fichiers numériques ou les détails du produit physique, le prix et les informations de livraison. Chaque annonce est vérifiée avant publication.',
      'step3.t': 'Soyez payé à la vente', 'step3.d': 'Les fichiers numériques sont livrés automatiquement et les commandes physiques passent en traitement, pendant que vous suivez vos revenus sur votre tableau de bord.',
      'trust.title': 'Achetez en toute confiance',
      'trust.t1.t': 'Livraison instantanée ou suivie', 'trust.t1.d': "Téléchargez vos fichiers numériques immédiatement ou suivez vos commandes physiques jusqu'à votre porte.",
      'trust.t2.t': 'Paiement sécurisé', 'trust.t2.d': 'Les paiements sont traités par des prestataires de confiance, pas sur nos propres pages.',
      'trust.t3.t': 'Annonces vérifiées', 'trust.t3.d': "Chaque produit est vérifié par notre équipe avant d'être visible par les acheteurs.",
      'trust.t4.t': 'Commandes et bibliothèque au même endroit', 'trust.t4.d': 'Accédez à vos téléchargements numériques à tout moment et suivez vos commandes physiques.',
      'faq.title': 'Questions fréquentes',
      'faq.q1.q': 'Comment acheter un produit ?', 'faq.q1.a': "Trouvez un produit, ajoutez-le au panier puis payez. Un compte NEYZAJ est nécessaire pour conserver votre bibliothèque numérique et votre historique de commandes.",
      'faq.q2.q': 'Comment recevoir les produits numériques et physiques ?', 'faq.q2.a': 'Les produits numériques peuvent être téléchargés dès la confirmation du paiement. Les produits physiques incluent les détails de livraison au moment du paiement et des mises à jour du statut de la commande.',
      'faq.q3.q': 'Que puis-je vendre sur NEYZAJ GLOBAL ?', 'faq.q3.a': 'Des produits numériques (eBooks, PDF, modèles, cours, agendas, designs) et des produits physiques conformes aux standards de la plateforme.',
      'faq.q4.q': 'Combien NEYZAJ GLOBAL facture-t-il aux vendeurs ?', 'faq.q4.a': 'Nous prélevons 15% de chaque vente et vous gardez les 85% restants.',
      'faq.q5.q': 'Comment voir mes revenus et mes commandes ?', 'faq.q5.a': 'Votre tableau de bord vendeur regroupe vos produits, commandes, statut de livraison, ventes et revenus au même endroit.',
      'faq.q6.q': 'Qui vérifie les produits ?', 'faq.q6.a': 'Notre équipe examine chaque produit avant sa publication, afin que les acheteurs ne voient que des annonces conformes à nos standards.',
      'news.title': 'Recevez les nouveaux produits par email',
      'news.body': 'Des emails occasionnels sur les nouveaux vendeurs et produits. Désabonnement possible à tout moment.',
      'news.label': 'Adresse email', 'news.btn': "S'abonner",
      'news.ok': 'Merci ! Vous êtes abonné.', 'news.invalid': 'Saisissez une adresse email valide.', 'news.fail': 'Une erreur est survenue. Réessayez.',
      'final.title': 'Prêt à acheter votre premier produit ou à vendre le vôtre ?', 'final.browse': 'Parcourir les produits',
      'tagline': 'Créez. Vendez. Gagnez. Partout.',
      'f.market': 'Marché', 'f.all': 'Tous les produits', 'f.account': 'Mon compte',
      'f.sellers': 'Vendeurs', 'f.become': 'Devenir vendeur', 'f.dash': 'Tableau de bord vendeur', 'f.how': 'Comment fonctionne la vente',
      'f.company': 'Entreprise', 'f.contact': 'Contactez-nous', 'f.terms': 'Conditions', 'f.privacy': 'Confidentialité',
      'f.rights': '© 2026 NEYZAJ GLOBAL. Tous droits réservés.',
      'maint.alert': 'NEYZAJ GLOBAL passe en maintenance. Cette page va bientôt se recharger.'
    },
    ar: {
      'skip': 'تخطَّ إلى المحتوى',
      'nav.marketplace': 'السوق', 'nav.categories': 'الفئات', 'nav.sell': 'البيع على NEYZAJ', 'nav.about': 'من نحن',
      'auth.login': 'تسجيل الدخول', 'auth.signup': 'إنشاء حساب',
      'hero.t1': 'أنشئ. بِعْ.', 'hero.t2': 'اربح. في أي مكان.',
      'hero.sub': 'NEYZAJ GLOBAL هي المكان الذي يعرض فيه المبدعون والبائعون منتجات رقمية ومادية، مع تنزيل فوري للمنتجات الرقمية وتتبُّع واضح للطلبات المادية.',
      'search.label': 'ابحث عن المنتجات', 'search.ph': 'ابحث عن كتب إلكترونية وقوالب ومنتجات مادية...', 'search.btn': 'بحث',
      'cta.sell': 'ابدأ البيع', 'cta.browse': 'تصفّح جميع المنتجات',
      'cat.title': 'اعثر على المنتجات الرقمية والمادية في مكان واحد',
      'cat.sub': 'تصفّح الموارد الرقمية للتنزيل الفوري إلى جانب المنتجات المادية التي تُشحن إلى المشترين.',
      'cat.ebooks.t': 'كتب إلكترونية وأدلة', 'cat.ebooks.d': 'أدلة رقمية وكراسات تمارين وإصدارات قابلة للقراءة.',
      'cat.templates.t': 'قوالب', 'cat.templates.d': 'مستندات وجداول وعروض تقديمية جاهزة للاستخدام.',
      'cat.courses.t': 'دورات', 'cat.courses.d': 'دروس عملية وموارد تعليمية رقمية.',
      'cat.planners.t': 'مخططات', 'cat.planners.d': 'مخططات رقمية وقابلة للطباعة للعمل والحياة اليومية.',
      'cat.designs.t': 'تصاميم وموارد إبداعية', 'cat.designs.d': 'شعارات ورسومات ونماذج أولية وموارد إبداعية.',
      'cat.physical.t': 'منتجات مادية ويومية', 'cat.physical.d': 'منتجات تُشحن مباشرةً إلى المشترين مع إمكانية التتبُّع.',
      'sell.kicker': 'كيف يعمل البيع',
      'sell.t1': 'حوّل ما تعرفه وتصنعه إلى', 'sell.t2': 'دخل واضح.',
      'sell.body': 'افتح متجرًا، وأضف منتجات رقمية أو مادية، وبِع للمشترين حول العالم. تأخذ NEYZAJ GLOBAL نسبة 15% من كل عملية بيع، وتحتفظ أنت بنسبة 85%.',
      'sell.cta': 'افتح متجرك',
      'step1.t': 'سجّل كبائع', 'step1.d': 'أنشئ حسابك وأعدّ ملف متجرك في دقائق قليلة.',
      'step2.t': 'ارفع منتجك', 'step2.d': 'أضف الملفات الرقمية أو تفاصيل المنتج المادي والسعر ومعلومات الشحن. تتم مراجعة كل منتج قبل نشره.',
      'step3.t': 'احصل على أموالك عند البيع', 'step3.d': 'يتم تسليم الملفات الرقمية تلقائيًا وتنتقل الطلبات المادية إلى مرحلة التجهيز، بينما تتابع أرباحك في لوحة التحكم.',
      'trust.title': 'تسوّق بثقة',
      'trust.t1.t': 'تسليم فوري أو قابل للتتبُّع', 'trust.t1.d': 'نزّل ملفاتك الرقمية فورًا أو تابع طلباتك المادية حتى وصولها إلى باب منزلك.',
      'trust.t2.t': 'دفع آمن', 'trust.t2.d': 'تتم معالجة المدفوعات عبر مزوّدي دفع موثوقين، وليس على صفحاتنا الخاصة.',
      'trust.t3.t': 'منتجات تمت مراجعتها', 'trust.t3.d': 'يتحقق فريقنا من كل منتج قبل أن يراه المشترون.',
      'trust.t4.t': 'الطلبات والمكتبة في مكان واحد', 'trust.t4.d': 'الوصول إلى تنزيلاتك الرقمية في أي وقت ومتابعة تحديثات طلباتك المادية.',
      'faq.title': 'أسئلة وأجوبة',
      'faq.q1.q': 'كيف أشتري منتجًا؟', 'faq.q1.a': 'اختر منتجًا وأضفه إلى سلة التسوّق ثم أكمل الدفع. تحتاج إلى حساب NEYZAJ حتى يتم حفظ مكتبتك الرقمية وسجل طلباتك.',
      'faq.q2.q': 'كيف أستلم المنتجات الرقمية والمادية؟', 'faq.q2.a': 'يمكن تنزيل المنتجات الرقمية فور تأكيد الدفع، وتتضمّن المنتجات المادية تفاصيل التوصيل عند الدفع وتحديثات حالة الطلب.',
      'faq.q3.q': 'ماذا يمكنني أن أبيع على NEYZAJ GLOBAL؟', 'faq.q3.a': 'منتجات رقمية (كتب إلكترونية وملفات PDF وقوالب ودورات ومخططات وتصاميم) ومنتجات مادية تستوفي معايير المنصة.',
      'faq.q4.q': 'كم تتقاضى NEYZAJ GLOBAL من البائعين؟', 'faq.q4.a': 'نأخذ نسبة 15% من كل عملية بيع، وتحتفظ أنت بنسبة 85% المتبقية.',
      'faq.q5.q': 'كيف أرى أرباحي وطلباتي؟', 'faq.q5.a': 'تعرض لوحة تحكم البائع الخاصة بك منتجاتك وطلباتك وحالة الشحن/التوصيل ومبيعاتك وأرباحك في مكان واحد.',
      'faq.q6.q': 'من يراجع المنتجات؟', 'faq.q6.a': 'يراجع فريقنا كل منتج قبل نشره، حتى لا يرى المشترون سوى المنتجات التي تستوفي معاييرنا.',
      'news.title': 'احصل على المنتجات الجديدة في بريدك الإلكتروني',
      'news.body': 'رسائل بريد إلكتروني غير متكررة حول البائعين والمنتجات الجديدة. يمكنك إلغاء الاشتراك في أي وقت.',
      'news.label': 'البريد الإلكتروني', 'news.btn': 'اشترك',
      'news.ok': 'شكرًا! تم اشتراكك.', 'news.invalid': 'أدخل عنوان بريد إلكتروني صحيحًا.', 'news.fail': 'حدث خطأ ما. حاول مرة أخرى.',
      'final.title': 'هل أنت مستعد لشراء منتجك الأول أو بيع منتجك الخاص؟', 'final.browse': 'تصفّح المنتجات',
      'tagline': 'أنشئ. بِع. اربح. في أي مكان.',
      'f.market': 'السوق', 'f.all': 'جميع المنتجات', 'f.account': 'حسابي',
      'f.sellers': 'البائعون', 'f.become': 'كن بائعًا', 'f.dash': 'لوحة تحكم البائع', 'f.how': 'كيف يعمل البيع',
      'f.company': 'الشركة', 'f.contact': 'تواصل معنا', 'f.terms': 'الشروط', 'f.privacy': 'الخصوصية',
      'f.rights': '© 2026 NEYZAJ GLOBAL. جميع الحقوق محفوظة.',
      'maint.alert': 'يدخل NEYZAJ GLOBAL الآن في وضع الصيانة. سيتم تحديث هذه الصفحة خلال لحظات.'
    },
    pt: {
      'skip': 'Ir para o conteúdo',
      'nav.marketplace': 'Mercado', 'nav.categories': 'Categorias', 'nav.sell': 'Vender na NEYZAJ', 'nav.about': 'Sobre nós',
      'auth.login': 'Entrar', 'auth.signup': 'Criar conta',
      'hero.t1': 'Crie. Venda.', 'hero.t2': 'Ganhe. Em qualquer lugar.',
      'hero.sub': 'A NEYZAJ GLOBAL é onde criadores e vendedores oferecem produtos digitais e físicos, com download instantâneo para itens digitais e rastreamento claro de pedidos para itens físicos.',
      'search.label': 'Pesquisar produtos', 'search.ph': 'Pesquisar eBooks, modelos, produtos físicos...', 'search.btn': 'Pesquisar',
      'cta.sell': 'Começar a vender', 'cta.browse': 'Ver todos os produtos',
      'cat.title': 'Encontre produtos digitais e físicos em um só lugar',
      'cat.sub': 'Explore recursos digitais para download instantâneo junto com produtos físicos enviados aos compradores.',
      'cat.ebooks.t': 'eBooks e guias', 'cat.ebooks.d': 'Guias digitais, cadernos de exercícios e edições para ler em qualquer dispositivo.',
      'cat.templates.t': 'Modelos', 'cat.templates.d': 'Documentos, planilhas e apresentações prontos para usar.',
      'cat.courses.t': 'Cursos', 'cat.courses.d': 'Aulas práticas e recursos de aprendizagem digital.',
      'cat.planners.t': 'Planejadores', 'cat.planners.d': 'Planejadores digitais e para imprimir, para o trabalho e a vida pessoal.',
      'cat.designs.t': 'Designs e recursos gráficos', 'cat.designs.d': 'Logotipos, ilustrações, mockups e recursos criativos.',
      'cat.physical.t': 'Produtos físicos e do dia a dia', 'cat.physical.d': 'Produtos enviados diretamente aos compradores com rastreamento.',
      'sell.kicker': 'Como funciona a venda',
      'sell.t1': 'Transforme o que você sabe fazer em', 'sell.t2': 'renda garantida.',
      'sell.body': 'Abra uma loja, publique produtos digitais ou físicos e venda para compradores em todo o mundo. A NEYZAJ GLOBAL cobra 15% de cada venda. Você fica com 85%.',
      'sell.cta': 'Abrir sua loja',
      'step1.t': 'Cadastre-se como vendedor', 'step1.d': 'Crie sua conta e configure o perfil da sua loja em poucos minutos.',
      'step2.t': 'Publique seu produto', 'step2.d': 'Adicione arquivos digitais ou os detalhes do produto físico, preço e informações de envio. Todo anúncio é analisado antes de ficar visível.',
      'step3.t': 'Receba quando vender', 'step3.d': 'Os arquivos digitais são entregues automaticamente e os pedidos físicos seguem para o envio, enquanto você acompanha seus ganhos no painel.',
      'trust.title': 'Compre com confiança',
      'trust.t1.t': 'Entrega instantânea ou rastreada', 'trust.t1.d': 'Baixe seus arquivos digitais imediatamente ou acompanhe seus pedidos físicos até a entrega.',
      'trust.t2.t': 'Pagamento seguro', 'trust.t2.d': 'Os pagamentos são processados por provedores de pagamento confiáveis, não em nossas próprias páginas.',
      'trust.t3.t': 'Anúncios revisados', 'trust.t3.d': 'Todo produto é verificado pela nossa equipe antes de ficar visível para os compradores.',
      'trust.t4.t': 'Pedidos e biblioteca em um só lugar', 'trust.t4.d': 'Acesse seus downloads digitais a qualquer momento e acompanhe as atualizações dos pedidos físicos.',
      'faq.title': 'Perguntas frequentes',
      'faq.q1.q': 'Como compro um produto?', 'faq.q1.a': 'É necessário ter uma conta NEYZAJ para manter sua biblioteca digital e histórico de pedidos salvos. Encontre um produto, adicione ao carrinho e finalize a compra.',
      'faq.q2.q': 'Como recebo produtos digitais e físicos?', 'faq.q2.a': 'Produtos digitais podem ser baixados logo após a confirmação do pagamento. Produtos físicos incluem detalhes de entrega no checkout e atualizações do status do pedido.',
      'faq.q3.q': 'O que posso vender na NEYZAJ GLOBAL?', 'faq.q3.a': 'Produtos digitais (eBooks, PDFs, modelos, cursos, planejadores, designs) e produtos físicos que atendam aos padrões da plataforma.',
      'faq.q4.q': 'Quanto a NEYZAJ GLOBAL cobra dos vendedores?', 'faq.q4.a': 'Cobramos 15% de cada venda e você fica com os outros 85%.',
      'faq.q5.q': 'Como vejo meus ganhos e pedidos?', 'faq.q5.a': 'Seu painel de vendedor mostra produtos, pedidos, status de envio/entrega, vendas e ganhos em um só lugar.',
      'faq.q6.q': 'Quem verifica os produtos?', 'faq.q6.a': 'Nossa equipe revisa todo produto antes de publicá-lo, para que os compradores vejam apenas anúncios que atendem aos nossos padrões.',
      'news.title': 'Receba novos produtos no seu email',
      'news.body': 'Emails ocasionais sobre novos vendedores e produtos. Cancele a inscrição quando quiser.',
      'news.label': 'Endereço de email', 'news.btn': 'Inscrever-se',
      'news.ok': 'Obrigado! Você está inscrito.', 'news.invalid': 'Digite um endereço de email válido.', 'news.fail': 'Algo deu errado. Tente novamente.',
      'final.title': 'Pronto para comprar seu primeiro produto ou vender o seu?', 'final.browse': 'Ver produtos',
      'tagline': 'Crie. Venda. Ganhe. Em qualquer lugar.',
      'f.market': 'Mercado', 'f.all': 'Todos os produtos', 'f.account': 'Minha conta',
      'f.sellers': 'Vendedores', 'f.become': 'Tornar-se vendedor', 'f.dash': 'Painel do vendedor', 'f.how': 'Como funciona a venda',
      'f.company': 'Empresa', 'f.contact': 'Fale conosco', 'f.terms': 'Termos', 'f.privacy': 'Privacidade',
      'f.rights': '© 2026 NEYZAJ GLOBAL. Todos os direitos reservados.',
      'maint.alert': 'A NEYZAJ GLOBAL está entrando em manutenção. Esta página será atualizada em instantes.'
    }
  };

  var RTL = { ar: true };
  var LABELS = { en: 'English', sw: 'Kiswahili', fr: 'Français', ar: 'العربية', pt: 'Português' };

  var KEY = 'neyzaj_lang';
  var lang = 'en';

  function read() { try { return localStorage.getItem(KEY); } catch (e) { return null; } }
  function write(v) { try { localStorage.setItem(KEY, v); } catch (e) {} }

  // Used by other scripts: NEYZAJ_T('news.ok', 'English fallback')
  window.NEYZAJ_T = function (key, fallback) {
    var dict = DICTS[lang];
    return (dict && dict[key]) ? dict[key] : fallback;
  };

  function apply(next) {
    lang = DICTS[next] ? next : 'en';
    var dict = DICTS[lang];
    document.documentElement.lang = lang;
    document.documentElement.dir = RTL[lang] ? 'rtl' : 'ltr';
    document.querySelectorAll('[data-i18n]').forEach(function (el) {
      if (el.dataset.en === undefined) el.dataset.en = el.textContent;
      var k = el.getAttribute('data-i18n');
      el.textContent = (dict && dict[k]) ? dict[k] : el.dataset.en;
    });
    document.querySelectorAll('[data-i18n-ph]').forEach(function (el) {
      if (el.dataset.enPh === undefined) el.dataset.enPh = el.getAttribute('placeholder') || '';
      var k = el.getAttribute('data-i18n-ph');
      el.setAttribute('placeholder', (dict && dict[k]) ? dict[k] : el.dataset.enPh);
    });
    var toggle = document.getElementById('langToggle');
    if (toggle) {
      toggle.setAttribute('aria-label', 'Change language, currently ' + (LABELS[lang] || 'English'));
    }
    document.querySelectorAll('[data-lang]').forEach(function (b) {
      var active = b.getAttribute('data-lang') === lang;
      b.setAttribute('aria-checked', String(active));
      var check = b.querySelector('.lang-check');
      if (check) check.style.opacity = active ? '1' : '0';
    });
    window.dispatchEvent(new CustomEvent('langchange', { detail: lang }));
  }

  document.querySelectorAll('[data-lang]').forEach(function (b) {
    b.addEventListener('click', function () {
      var next = b.getAttribute('data-lang');
      write(next);
      apply(next);
    });
  });

  var saved = read();
  apply(saved && (saved === 'en' || DICTS[saved]) ? saved : 'en');
})();
