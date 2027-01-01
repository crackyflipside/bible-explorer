# Hand-checked Wikipedia targets (the build assistant). id -> title. Verified by verify_curated.py against the live article summary.
# Rule: only the dominant (most-mentioned) namesake is linked, and only when its dates/relations match the article; others stay unlinked.
C = {
# people, qualified/namesake
'person:jacob-israel':'Jacob','person:joshua-1727':'Joshua','person:joseph-son-of-jacob':'Joseph (Genesis)','person:esau-edom':'Esau',
'person:pharaoh-of-the-exodus':'Pharaoh of the Exodus','person:jeremiah-853':'Jeremiah','person:joab-1617':'Joab','person:hezekiah-1512':'Hezekiah',
'person:elijah-1131':'Elijah','person:jonathan-1692':'Jonathan (1 Samuel)','person:jeroboam-872':'Jeroboam','person:ahab-113':'Ahab','person:daniel-975':'Daniel (biblical figure)',
'person:jehoshaphat-808':'Jehoshaphat','person:eleazar-1062':'Eleazar','person:asa-318':'Asa of Judah','person:baal-573':'Baal','person:zedekiah-1950':'Zedekiah',
'person:mordecai-2107':'Mordecai','person:josiah-1730':'Josiah','person:jehu-817':'Jehu','person:noah':'Noah','person:zadok-2973':'Zadok','person:ahaz-118':'Ahaz',
'person:abimelech-41':'Abimelech (Judges)','person:amaziah-214':'Amaziah of Judah','person:uzziah-375':'Uzziah','person:asaph-levite':'Asaph (biblical figure)','person:judah-patriarch':'Judah (son of Jacob)',
'person:nathan-2153':'Nathan (prophet)','person:caleb-537':'Caleb','person:ahaziah-121':'Ahaziah of Israel','person:gedaliah-1287':'Gedaliah','person:jehoiada-793':'Jehoiada','person:korah-levite':'Korah',
'person:adonijah-97':'Adonijah','person:manasseh-son-of-hezekiah':'Manasseh of Judah','person:abimelech-king-of-gerar':'Abimelech','person:hiram-1532':'Hiram I','person:joash-1633':'Jehoash of Judah',
'person:nehemiah-2172':'Nehemiah','person:ezra-1245':'Ezra','person:amnon-232':'Amnon','person:baruch-410':'Baruch ben Neriah','person:ishmael-631':'Ishmael','person:ishmael-son-of-hagar':'Ishmael',
'person:mary-mother-of-jesus':'Mary, mother of Jesus','person:athaliah-359':'Athaliah','person:benjamin-patriarch':'Benjamin','person:james-son-of-zebedee':'James, son of Zebedee',
'person:sisera-army-captain':'Sisera','person:joseph-marys-husband':'Joseph (father of Jesus)',
'person:phinehas-levite':'Phinehas','person:darius-978':'Darius the Mede','person:levi-patriarch':'Levi','person:miriam-2087':'Miriam','person:omri-2243':'Omri','person:tamar-2822':'Tamar (Genesis)',
'person:mephibosheth-1999':'Mephibosheth','person:deborah-997':'Deborah','person:naaman-2122':'Naaman','person:lazarus-1812':'Lazarus of Bethany','person:mary-sister-of-lazarus':'Mary of Bethany',
'person:james-brother-of-jesus':'James, brother of Jesus','person:enoch-father-of-methuselah':'Enoch (ancestor of Noah)','person:nahor-brother-of-abraham':'Nahor, son of Terah','person:manasseh-son-of-joseph':'Tribe of Manasseh',
'person:abigail-26':'Abigail','person:jehoahaz-784':'Jehoahaz of Israel','person:jeroboam-873':'Jeroboam II','person:ahimaaz-144':'Ahimaaz','person:kish-1784':'Kish (Bible)',
'person:amos-238':'Amos (prophet)','person:obadiah-2215':'Obadiah','person:zephaniah-3039':'Zephaniah','person:gamaliel-1276':'Gamaliel','person:michael-2068':'Michael (archangel)',
'person:joseph-of-arimathea':'Joseph of Arimathea','person:ananias-disciple-at-damascus':'Ananias of Damascus','person:aquila':'Priscilla and Aquila','person:priscilla':'Priscilla and Aquila',
'person:herod-agrippa-i':'Herod Agrippa','person:tilgath-pilneser':'Tiglath-Pileser III','person:bashemath':None,
'person:mary-magdalene':'Mary Magdalene','person:herod-antipas':'Herod Antipas','person:herodias':'Herodias','person:herod':'Herod the Great',
'person:james-son-of-alphaeus':'James, son of Alphaeus','person:philip-the-apostle':'Philip the Apostle','person:simon-zelotes':'Simon the Zealot','person:simon-the-sorcerer':'Simon Magus','person:judas-barsabas':'Judas Barsabbas',
'person:stephen':'Saint Stephen','person:john-mark':'John Mark','person:judas-of-galilee':'Judas of Galilee',
# core persons/gods
'person:god':'God','person:jesus-christ':'Jesus','person:paul':'Paul the Apostle','person:simon-peter':'Saint Peter','person:moab':None,'person:nebuchadnezzar':'Nebuchadnezzar II','person:rebekah':'Rebecca (biblical figure)',
'person:kohath':'Kohath','person:baasha':'Baasha of Israel','person:nebat':None,'person:timotheus':'Saint Timothy','person:uriah':'Uriah the Hittite','person:jehoiachin':'Jehoiachin','person:cyrus':'Cyrus the Great',
'person:hadarezer':'Hadadezer','person:meshach':'Shadrach, Meshach, and Abednego','person:ahithophel':'Ahithophel','person:ornan':'Araunah','person:cain':'Cain and Abel','person:abel':'Cain and Abel','person:rabshakeh':'Rabshakeh',
'person:pharez':'Perez (biblical figure)','person:hamor':None,'person:abihu':'Nadab and Abihu','person:agrippa':'Herod Agrippa II','person:andrew':'Andrew the Apostle',
'person:portius-festus':'Porcius Festus','person:thomas':'Thomas the Apostle','person:titus':'Saint Titus','person:hannah':'Hannah (biblical figure)','person:melchisedec':'Melchizedek','person:arphaxad':'Arpachshad',
'person:belshazzar':'Belshazzar','person:elisabeth':'Elizabeth (biblical figure)','person:felix':'Antonius Felix','person:matthew':'Matthew the Apostle','person:molech':'Moloch','person:zelophehad':'Zelophehad','person:dagon':'Dagon',
'person:the-giant-in-gath':'Goliath','person:pharaoh-nechoh':'Necho II','person:ephron':None,'person:kedar':None,'person:remaliah':None,
'person:ahasuerus':'Ahasuerus','person:rehoboam':'Rehoboam','person:sennacherib':'Sennacherib','person:midian':None,
# groups
'group:nation-of-israel':'Israelites','group:magi':'Biblical Magi','group:romans':None,
# places w/ namesake collisions
'place:moab':'Moab','place:judah':'Kingdom of Judah','place:gad':'Tribe of Gad','place:asher':'Tribe of Asher','place:naphtali':'Tribe of Naphtali','place:zebulun':'Tribe of Zebulun','place:issachar':'Tribe of Issachar','place:reuben':'Tribe of Reuben',
'place:antioch-syria':'Antioch','place:antioch-pisidia':'Antioch of Pisidia','place:caesarea':'Caesarea Maritima','place:caesarea-philippi':'Caesarea Philippi','place:jerusalem':'Jerusalem',
'place:river-of-arnon':'Wadi Mujib','place:wilderness-of-sinai':'Sinai Peninsula','place:valley-of-achor':'Achor',
'place:east':None,'place:plain':None,'place:forest':None,'place:field':None,'place:angle':None,'place:tower-1177':None,
# events
'event:exodus-from-egypt':'The Exodus','event:the-last-supper':'Last Supper','event:the-great-flood':'Genesis flood narrative','event:sodom-destroyed':'Sodom and Gomorrah','event:ten-commandments-given':'Ten Commandments',
'event:david-kills-goliath':'David and Goliath','event:the-transfiguration':'Transfiguration of Jesus','event:jerusalem-council':'Council of Jerusalem','event:feeding-of-five-thousand':'Feeding the multitude',
'event:jesus-walks-on-water':'Jesus walking on water','event:temptations-of-jesus':'Temptation of Christ','event:the-fall':'Fall of man','event:birth-of-jesus':'Nativity of Jesus','event:lazarus-raised-from-the-dead':'Raising of Lazarus',
'event:feast-of-tabernacles':'Sukkot','event:feast-of-dedication':'Hanukkah','event:fall-of-jerusalem':'Siege of Jerusalem (587 BC)','event:fall-of-babylon':'Fall of Babylon',
'event:creation-of-all-things':'Genesis creation narrative','event:the-samaritan-woman':'Samaritan woman at the well','event:peter-preaches-at-pentecost':'Pentecost','event:saul-is-converted':'Conversion of Paul the Apostle',
'event:paul-preaches-in-athens':'Areopagus sermon','event:jesus-and-nicodemus':'Nicodemus','event:temple-cleansed':'Cleansing of the Temple',
'event:healing-blind-bartimaeus':'Bartimaeus','event:crucifixion-and-burial':'Crucifixion of Jesus','event:resurrection-and-ascension':'Resurrection of Jesus','event:daniel-interprets-nebuchadnezzars-dream':"Daniel in the lions' den",
'event:prophecies-of-jeremiah':'Book of Jeremiah','event:prophecies-of-isaiah':'Book of Isaiah','event:prophecies-of-ezekiel':'Book of Ezekiel','event:prophecies-of-daniel':'Book of Daniel','event:prophecies-of-zechariah':'Book of Zechariah',
'event:prophecies-of-hosea':'Book of Hosea','event:prophecies-of-amos':'Book of Amos','event:prophecies-of-micah':'Book of Micah','event:prophecies-of-joel':'Book of Joel','event:prophecies-of-habakkuk':'Book of Habakkuk',
'event:prophecies-of-malachi':'Book of Malachi','event:prophecies-of-zephaniah':'Book of Zephaniah','event:prophecies-of-jonah':'Book of Jonah','event:prophecies-of-nahum':'Book of Nahum','event:prophecies-of-haggai':'Book of Haggai','event:prophecies-of-obadiah':'Book of Obadiah',
'event:jobs-trial':'Book of Job','event:second-missionary-journey':'Paul the Apostle','event:first-missionary-journey':'Paul the Apostle','event:third-missionary-journey':'Paul the Apostle',
'event:upper-room-discourse':'Farewell Discourse','event:bread-of-life-sermon':'Bread of Life Discourse','event:the-good-shepherd-teaching':'Good Shepherd','event:gadarene-demoniacs':'Gadarene swine',
'event:healing-centurions-servant':'Healing the centurion\'s servant','event:bethesda-pool-healing':'Pool of Bethesda','event:peter-meets-cornelius':'Cornelius the Centurion','event:peters-confession-upon-this-rock':'Confession of Peter',
'event:conversion-of-ethiopian-eunuch':'Ethiopian eunuch','event:matthias-replaces-judas':'Matthias (apostle)','event:eutychus-revived':'Eutychus','event:stephen-is-stoned':'Saint Stephen','event:fig-tree-cursed':'Cursing of the fig tree',
'event:john-beheaded':'Beheading of John the Baptist','event:mission-to-antioch-in-pisidia':'Antioch of Pisidia','event:7-years-of-famine':'Joseph (Genesis)',
'event:ezra-reads-the-law':'Ezra','event:nehemiah-rebuilds-the-wall-of-jerusalem':'Nehemiah','event:construction-of-solomons-temple':"Solomon's Temple",'event:construction-of-the-second-temple':'Second Temple',
'event:tabernacle-built':'Tabernacle','event:wilderness-wanderings':'Book of Numbers','event:war-with-canaanites':'Conquest of Canaan','event:haman-plots-to-destroy-the-jews':'Book of Esther','event:esther-is-made-queen':'Esther',
'event:birth-of-john-the-baptist':'John the Baptist','event:creation-of-adam-and-eve':'Adam and Eve','event:god-instructs-noah-to-build-the-ark':"Noah's Ark",'event:god-makes-a-covenant-with-noah':'Noahide Laws',
'event:abraham-and-lot-separate':'Lot (biblical person)','event:mary-visits-elizabeth':'Visitation (Christianity)','event:temple-presentation-of-jesus':'Presentation of Jesus at the Temple','event:the-remnant-flees-to-egypt':None,
'event:paul-goes-before-agrippa':'Herod Agrippa II','event:deliverance-by-gideon':'Gideon','event:deliverance-by-barak-and-deborah':'Deborah','event:deliverance-by-jephthah':'Jephthah','event:deliverance-by-ehud':'Ehud',
'event:usurpation-by-abimelech':'Abimelech (Judges)','event:dividing-the-land':'Tribes of Israel','event:exiles-return-with-zerubbabel':'Zerubbabel','event:ahasuerus-feasts-and-vashti-is-deposed':'Vashti',
'event:john-the-baptist-begins-ministry':'John the Baptist','event:blind-man-healed':None,'event:healing-the-man-with-palsy':'Healing the paralytic at Capernaum','event:healing-canaanite-daughter':'Canaanite woman',
'event:corn-on-the-sabbath':None,'event:feeding-of-four-thousand':'Feeding the multitude','event:jesus-calls-matthew':'Matthew the Apostle','event:70-sent-out':'Seventy disciples','event:john-the-baptist-witnesses':'John the Baptist',

# auto-match results rejected after review (wrong namesake, wrong kind, disambiguation or name-list page)
'person:simon-the-tanner':None,'place:pai':None,'place:gozan':None,'place:ariel':None,'person:magdiel':None,'person:helek':None,'person:eshcol':None,'person:kittim':None,'person:ludim':None,'person:zuph':None,'person:maacah':None,
'person:alemeth':None,'person:demetrius':None,'person:jaalam':None,'person:tirzah':None,'person:salome':None,'person:jude':None,'person:micah-2049':None,'person:nathanael':None,'person:mahlon':None,'person:eliphalet':None,'person:beno':None,'person:hillel':None,
}

# themes and groups (concept/people articles; themes are related concepts, not the same thing)
C.update({
'theme:faith':'Faith in Christianity','theme:kingdom-of-god':'Kingdom of God','theme:salvation':'Salvation in Christianity','theme:grace':'Grace in Christianity','theme:steadfast-love':'Chesed','theme:holiness':'Holiness','theme:sin':'Sin',
'theme:atonement':'Atonement in Christianity','theme:righteousness':'Righteousness','theme:love':'Love','theme:peace':'Shalom','theme:glory':'Glory (religion)','theme:law':'Torah','theme:repentance':'Repentance','theme:resurrection':'Resurrection',
'theme:temple':'Temple in Jerusalem','theme:priesthood':'Priesthood (ancient Israel and Judah)','theme:messiah':'Messiah','theme:prophecy':'Biblical prophecy','theme:blessing':'Blessing','theme:wrath':'Wrath of God','theme:exile':'Babylonian captivity',
'theme:creation':'Genesis creation narrative','theme:worship':'Worship','theme:prayer':'Prayer','theme:wisdom':'Wisdom literature','theme:fear-of-the-lord':'Fear of God','theme:hope':'Hope','theme:forgiveness':'Forgiveness','theme:adoption':'Adoption (theology)',
'theme:church':'Church (congregation)','theme:idolatry':'Idolatry','theme:election':'Election (Christianity)','theme:day-of-the-lord':'Day of the Lord','theme:land':'Promised Land','theme:discipleship':'Discipleship','theme:judgment':'Divine judgment','theme:spirit':'Ruach',
'group:apostles':'Twelve Apostles','group:the-twelve-apostles':'Twelve Apostles','group:scribes':'Scribe','group:levites':'Levite','group:priests-aaronic':'Kohen','group:judges-of-israel':'Biblical judges','group:kings-of-israel-united':'United Monarchy',
'group:kings-of-israel-north':'Kingdom of Israel (Samaria)','group:egyptians':'Ancient Egypt','group:canaanites':'Canaanites','group:amalekites':'Amalek','group:moabites':'Moabites','group:ammonites':'Ammonites','group:edomites':'Edom',
'group:babylonians':'Chaldeans','group:romans':'Ancient Rome','group:gentiles':'Gentile','group:seven-deacons':'Seven Deacons','group:writing-prophets':'Latter Prophets',
})

C.update({'theme:glory':'Kavod','theme:wrath':'Divine retribution','theme:priesthood':'Kohen','theme:atonement':'Korban','group:ammonites':'Ammon','group:babylonians':'Babylonia'})
