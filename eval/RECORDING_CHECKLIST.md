# Recording checklist (100 clips)

These clips measure speech-to-text accuracy (WER/CER) per language and provider. `make eval` picks up every clip that exists and skips the rest, so you can record in batches.

## Before you start

- **Privacy first.** A voice is personal data. The clips stay on your computer: `eval/datasets/audio/clips/` is in `.gitignore`, so never force-add it. Say only the sentence: no names, phone numbers or addresses.
- **Other speakers.** Recording family or friends gives a fairer test (different voices, ages and accents). Ask each person first, tell them the clips are used only to measure the app, and delete their clips if they ask.
- **Format.** WAV, 16 kHz, mono, 16-bit, under 60 seconds: the same format the app records. A phone recording converts with:

  ```powershell
  ffmpeg -i recording.m4a -ac 1 -ar 16000 -sample_fmt s16 e01.wav
  ```

  In Audacity: set the project rate to 16000 Hz, make the track mono, and export as WAV (signed 16-bit PCM).
- **File names.** Save each clip as `eval/datasets/audio/clips/<language>/<scenario>.wav`. The File column below is relative to `eval/datasets/audio/`.

## How to read

- Read the sentence **as written**, at a normal speaking pace, as if telling an official about your problem. Say numbers the natural way ("45" as "forty-five" in that language).
- If you stumble or change a word, record it again: WER compares the transcript with the sentence below.
- **Conditions** (shown per clip) test robustness: about half in a quiet room, some with a fan or TV on, and some outdoors (a street, a balcony).
- Hold the phone as you normally would for a voice note.

## After recording

1. Run `make eval` once in fake mode to check that every file is found and valid. Invalid files are listed under "Errors" in the report.
2. Then run `make eval EVAL_MODE=live` with your keys to get the real WER per language and provider, and the end-of-speech-to-first-draft latency.
3. Tick the boxes below as you go.

## English (`en`)

| Done | File | Condition | Sentence |
|---|---|---|---|
| [ ] | `clips/en/e01.wav` | quiet room | My father's central government pension has not been credited for three months since he moved to a new bank branch. |
| [ ] | `clips/en/e02.wav` | quiet room | The train I booked was cancelled and the refund for my ticket has not come even after six weeks. |
| [ ] | `clips/en/e06.wav` | quiet room | I moved to another state for work and the ration shop here refuses my card under One Nation One Ration Card. |
| [ ] | `clips/en/e08.wav` | quiet room | I worked forty days under MGNREGA last year but my wages were never paid into my account. |
| [ ] | `clips/en/e10.wav` | quiet room | I applied for a house under PMAY-Urban two years ago and the status still shows pending. |
| [ ] | `clips/en/e11.wav` | quiet room | The CGHS wellness centre has not given my father his regular heart medicines for two months. |
| [ ] | `clips/en/e19.wav` | quiet room | My income tax refund has been pending for over a year even though my return was processed. |
| [ ] | `clips/en/e20.wav` | quiet room | My employer deducted provident fund from my salary but the money is not in my EPF account. |
| [ ] | `clips/en/e22.wav` | quiet room | The PM-KISAN instalments stopped coming to my account after the last two payments. |
| [ ] | `clips/en/e24.wav` | quiet room | The electricity in our street in Patna goes off every evening for five hours. |
| [ ] | `clips/en/e32.wav` | fan or TV on | Garbage has not been collected from our lane in Pune for two weeks. |
| [ ] | `clips/en/e34.wav` | fan or TV on | My brother was detained by the Railway Protection Force yesterday and we need to know under which order he is being held. |
| [ ] | `clips/en/e35.wav` | fan or TV on | I want copies of the contract and the payments for the highway repair work near my village. |
| [ ] | `clips/en/e39.wav` | fan or TV on | Please provide the stock register of free medicines at AIIMS for the last three months. |
| [ ] | `clips/en/e42.wav` | fan or TV on | Please give the quantity of grain allotted to our state under the free ration scheme for the last six months. |
| [ ] | `clips/en/e47.wav` | fan or TV on | I want the expenditure details of the road built by the municipal corporation in Bengaluru last year. |
| [ ] | `clips/en/e48.wav` | outdoors | I filed an RTI with the railways forty days ago and got no reply, so I want to appeal. |
| [ ] | `clips/en/e51.wav` | outdoors | My first appeal to the postal department was not decided in 45 days, so I want to go to the Information Commission. |
| [ ] | `clips/en/e53.wav` | outdoors | My pension grievance on CPGRAMS was closed saying it was forwarded, but nothing happened. I want to appeal. |
| [ ] | `clips/en/e55.wav` | outdoors | My land dispute is pending in the district court and I want the government to decide it. |

## Hindi (`hi`)

| Done | File | Condition | Sentence |
|---|---|---|---|
| [ ] | `clips/hi/e01.wav` | quiet room | मेरे पिताजी की केंद्र सरकार की पेंशन तीन महीने से नहीं आई है, जब से वे नई बैंक शाखा में गए हैं। |
| [ ] | `clips/hi/e02.wav` | quiet room | मैंने जो ट्रेन बुक की थी वह रद्द हो गई और छह हफ़्ते बाद भी टिकट का रिफ़ंड नहीं आया। |
| [ ] | `clips/hi/e06.wav` | quiet room | मैं काम के लिए दूसरे राज्य में आया हूँ और यहाँ की राशन दुकान वन नेशन वन राशन कार्ड के तहत मेरा कार्ड नहीं मान रही। |
| [ ] | `clips/hi/e08.wav` | quiet room | मैंने पिछले साल मनरेगा में चालीस दिन काम किया लेकिन मेरी मज़दूरी कभी मेरे खाते में नहीं आई। |
| [ ] | `clips/hi/e10.wav` | quiet room | मैंने दो साल पहले पीएम आवास योजना शहरी में घर के लिए आवेदन किया था और स्टेटस अब भी पेंडिंग दिखा रहा है। |
| [ ] | `clips/hi/e11.wav` | quiet room | सीजीएचएस वेलनेस सेंटर ने दो महीने से मेरे पिताजी को उनकी दिल की नियमित दवाइयाँ नहीं दी हैं। |
| [ ] | `clips/hi/e19.wav` | quiet room | मेरा इनकम टैक्स रिफ़ंड एक साल से ज़्यादा समय से अटका है, जबकि मेरा रिटर्न प्रोसेस हो चुका है। |
| [ ] | `clips/hi/e20.wav` | quiet room | मेरे मालिक ने मेरी तनख़्वाह से पीएफ़ काटा लेकिन वह पैसा मेरे ईपीएफ़ खाते में नहीं है। |
| [ ] | `clips/hi/e22.wav` | quiet room | पिछली दो किस्तों के बाद से पीएम-किसान की किस्तें मेरे खाते में आना बंद हो गई हैं। |
| [ ] | `clips/hi/e24.wav` | quiet room | पटना में हमारी गली में हर शाम पाँच घंटे बिजली चली जाती है। |
| [ ] | `clips/hi/e32.wav` | fan or TV on | पुणे में हमारी गली से दो हफ़्ते से कचरा नहीं उठाया गया। |
| [ ] | `clips/hi/e34.wav` | fan or TV on | मेरे भाई को कल रेलवे सुरक्षा बल ने हिरासत में लिया है और हमें जानना है कि उसे किस आदेश के तहत रखा गया है। |
| [ ] | `clips/hi/e35.wav` | fan or TV on | मुझे अपने गाँव के पास हाईवे मरम्मत के काम के ठेके और भुगतान की कॉपियाँ चाहिए। |
| [ ] | `clips/hi/e39.wav` | fan or TV on | कृपया पिछले तीन महीनों का एम्स में मुफ़्त दवाइयों का स्टॉक रजिस्टर दीजिए। |
| [ ] | `clips/hi/e42.wav` | fan or TV on | कृपया बताइए कि पिछले छह महीनों में मुफ़्त राशन योजना के तहत हमारे राज्य को कितना अनाज आवंटित हुआ। |
| [ ] | `clips/hi/e47.wav` | fan or TV on | मुझे बेंगलुरु में नगर निगम ने पिछले साल जो सड़क बनाई, उसके खर्च का ब्योरा चाहिए। |
| [ ] | `clips/hi/e48.wav` | outdoors | मैंने चालीस दिन पहले रेलवे में आरटीआई लगाई थी और कोई जवाब नहीं मिला, इसलिए मैं अपील करना चाहता हूँ। |
| [ ] | `clips/hi/e51.wav` | outdoors | डाक विभाग में मेरी पहली अपील का फ़ैसला 45 दिनों में नहीं हुआ, इसलिए मैं सूचना आयोग जाना चाहता हूँ। |
| [ ] | `clips/hi/e53.wav` | outdoors | सीपीग्राम्स पर मेरी पेंशन की शिकायत यह कहकर बंद कर दी गई कि उसे आगे भेज दिया गया है, लेकिन कुछ नहीं हुआ। मैं अपील करना चाहता हूँ। |
| [ ] | `clips/hi/e55.wav` | outdoors | मेरा ज़मीन का विवाद ज़िला अदालत में चल रहा है और मैं चाहता हूँ कि सरकार उसका फ़ैसला करे। |

## Bengali (`bn`)

| Done | File | Condition | Sentence |
|---|---|---|---|
| [ ] | `clips/bn/e01.wav` | quiet room | আমার বাবা নতুন ব্যাংক শাখায় যাওয়ার পর থেকে তিন মাস ধরে তাঁর কেন্দ্রীয় সরকারি পেনশন জমা হয়নি। |
| [ ] | `clips/bn/e02.wav` | quiet room | আমি যে ট্রেন বুক করেছিলাম সেটা বাতিল হয়ে গেছে, আর ছয় সপ্তাহ পরেও টিকিটের টাকা ফেরত আসেনি। |
| [ ] | `clips/bn/e06.wav` | quiet room | আমি কাজের জন্য অন্য রাজ্যে এসেছি, আর এখানকার রেশন দোকান ওয়ান নেশন ওয়ান রেশন কার্ডে আমার কার্ড নিচ্ছে না। |
| [ ] | `clips/bn/e08.wav` | quiet room | আমি গত বছর এমজিএনরেগা প্রকল্পে চল্লিশ দিন কাজ করেছি, কিন্তু আমার মজুরি কখনও আমার অ্যাকাউন্টে আসেনি। |
| [ ] | `clips/bn/e10.wav` | quiet room | আমি দুই বছর আগে প্রধানমন্ত্রী আবাস যোজনা শহরে বাড়ির জন্য আবেদন করেছিলাম, আর স্ট্যাটাস এখনও পেন্ডিং দেখাচ্ছে। |
| [ ] | `clips/bn/e11.wav` | quiet room | সিজিএইচএস ওয়েলনেস সেন্টার দুই মাস ধরে আমার বাবাকে তাঁর নিয়মিত হার্টের ওষুধ দেয়নি। |
| [ ] | `clips/bn/e19.wav` | quiet room | আমার রিটার্ন প্রসেস হয়ে গেলেও আমার আয়কর রিফান্ড এক বছরের বেশি সময় ধরে আটকে আছে। |
| [ ] | `clips/bn/e20.wav` | quiet room | আমার মালিক আমার বেতন থেকে পিএফ কেটেছে, কিন্তু সেই টাকা আমার ইপিএফ অ্যাকাউন্টে নেই। |
| [ ] | `clips/bn/e22.wav` | quiet room | শেষ দুটো কিস্তির পর থেকে পিএম-কিষাণের কিস্তি আমার অ্যাকাউন্টে আসা বন্ধ হয়ে গেছে। |
| [ ] | `clips/bn/e24.wav` | quiet room | পাটনায় আমাদের রাস্তায় প্রতিদিন সন্ধ্যায় পাঁচ ঘণ্টা বিদ্যুৎ থাকে না। |
| [ ] | `clips/bn/e32.wav` | fan or TV on | পুনেতে আমাদের গলি থেকে দুই সপ্তাহ ধরে আবর্জনা তোলা হয়নি। |
| [ ] | `clips/bn/e34.wav` | fan or TV on | আমার ভাইকে গতকাল রেলওয়ে সুরক্ষা বাহিনী আটক করেছে, আমাদের জানা দরকার কোন আদেশে তাকে আটকে রাখা হয়েছে। |
| [ ] | `clips/bn/e35.wav` | fan or TV on | আমার গ্রামের কাছে হাইওয়ে মেরামতের কাজের চুক্তি আর পেমেন্টের কপি আমি চাই। |
| [ ] | `clips/bn/e39.wav` | fan or TV on | অনুগ্রহ করে গত তিন মাসের এইমসের বিনামূল্যের ওষুধের স্টক রেজিস্টার দিন। |
| [ ] | `clips/bn/e42.wav` | fan or TV on | অনুগ্রহ করে জানান গত ছয় মাসে বিনামূল্যে রেশন প্রকল্পে আমাদের রাজ্যকে কত শস্য বরাদ্দ করা হয়েছে। |
| [ ] | `clips/bn/e47.wav` | fan or TV on | বেঙ্গালুরুতে পুরসভা গত বছর যে রাস্তা তৈরি করেছে তার খরচের বিবরণ আমি চাই। |
| [ ] | `clips/bn/e48.wav` | outdoors | আমি চল্লিশ দিন আগে রেলওয়েতে আরটিআই করেছিলাম, কোনো উত্তর পাইনি, তাই আমি আপিল করতে চাই। |
| [ ] | `clips/bn/e51.wav` | outdoors | ডাক বিভাগে আমার প্রথম আপিলের নিষ্পত্তি ৪৫ দিনে হয়নি, তাই আমি তথ্য কমিশনে যেতে চাই। |
| [ ] | `clips/bn/e53.wav` | outdoors | সিপিগ্রামসে আমার পেনশনের অভিযোগ অন্য দপ্তরে পাঠানো হয়েছে বলে বন্ধ করে দেওয়া হয়েছে, কিন্তু কিছুই হয়নি। আমি আপিল করতে চাই। |
| [ ] | `clips/bn/e55.wav` | outdoors | আমার জমির বিবাদ জেলা আদালতে বিচারাধীন, আর আমি চাই সরকার সেটার মীমাংসা করুক। |

## Marathi (`mr`)

| Done | File | Condition | Sentence |
|---|---|---|---|
| [ ] | `clips/mr/e01.wav` | quiet room | माझे वडील नव्या बँक शाखेत गेल्यापासून तीन महिने त्यांची केंद्र सरकारची पेन्शन जमा झालेली नाही. |
| [ ] | `clips/mr/e02.wav` | quiet room | मी बुक केलेली ट्रेन रद्द झाली आणि सहा आठवडे झाले तरी तिकिटाचे पैसे परत आलेले नाहीत. |
| [ ] | `clips/mr/e06.wav` | quiet room | मी कामासाठी दुसऱ्या राज्यात आलो आहे आणि इथले रेशन दुकान वन नेशन वन रेशन कार्ड अंतर्गत माझे कार्ड स्वीकारत नाही. |
| [ ] | `clips/mr/e08.wav` | quiet room | मी गेल्या वर्षी मनरेगामध्ये चाळीस दिवस काम केले, पण माझी मजुरी कधीच माझ्या खात्यात जमा झाली नाही. |
| [ ] | `clips/mr/e10.wav` | quiet room | मी दोन वर्षांपूर्वी प्रधानमंत्री आवास योजना शहरी अंतर्गत घरासाठी अर्ज केला होता आणि स्टेटस अजूनही पेंडिंग दाखवतो. |
| [ ] | `clips/mr/e11.wav` | quiet room | सीजीएचएस वेलनेस सेंटरने दोन महिन्यांपासून माझ्या वडिलांना त्यांची नियमित हृदयाची औषधे दिलेली नाहीत. |
| [ ] | `clips/mr/e19.wav` | quiet room | माझे रिटर्न प्रोसेस झाले असूनही माझा आयकर परतावा एक वर्षाहून अधिक काळ अडकला आहे. |
| [ ] | `clips/mr/e20.wav` | quiet room | माझ्या मालकाने माझ्या पगारातून पीएफ कापला, पण ते पैसे माझ्या ईपीएफ खात्यात नाहीत. |
| [ ] | `clips/mr/e22.wav` | quiet room | शेवटच्या दोन हप्त्यांनंतर पीएम-किसानचे हप्ते माझ्या खात्यात येणे बंद झाले आहे. |
| [ ] | `clips/mr/e24.wav` | quiet room | पाटण्यात आमच्या गल्लीत रोज संध्याकाळी पाच तास वीज जाते. |
| [ ] | `clips/mr/e32.wav` | fan or TV on | पुण्यात आमच्या गल्लीतून दोन आठवड्यांपासून कचरा उचललेला नाही. |
| [ ] | `clips/mr/e34.wav` | fan or TV on | माझ्या भावाला काल रेल्वे सुरक्षा दलाने ताब्यात घेतले आणि त्याला कोणत्या आदेशाखाली ठेवले आहे हे आम्हाला जाणून घ्यायचे आहे. |
| [ ] | `clips/mr/e35.wav` | fan or TV on | माझ्या गावाजवळच्या महामार्ग दुरुस्ती कामाचा करार आणि त्याच्या देयकांच्या प्रती मला हव्या आहेत. |
| [ ] | `clips/mr/e39.wav` | fan or TV on | कृपया गेल्या तीन महिन्यांचे एम्समधील मोफत औषधांचे स्टॉक रजिस्टर द्या. |
| [ ] | `clips/mr/e42.wav` | fan or TV on | कृपया सांगा की गेल्या सहा महिन्यांत मोफत रेशन योजनेअंतर्गत आमच्या राज्याला किती धान्य दिले गेले. |
| [ ] | `clips/mr/e47.wav` | fan or TV on | बेंगळुरूमध्ये महानगरपालिकेने गेल्या वर्षी बांधलेल्या रस्त्याच्या खर्चाचा तपशील मला हवा आहे. |
| [ ] | `clips/mr/e48.wav` | outdoors | मी चाळीस दिवसांपूर्वी रेल्वेकडे आरटीआय अर्ज केला आणि काहीच उत्तर आले नाही, म्हणून मला अपील करायचे आहे. |
| [ ] | `clips/mr/e51.wav` | outdoors | टपाल विभागाकडे केलेल्या माझ्या पहिल्या अपिलाचा निर्णय 45 दिवसांत झाला नाही, म्हणून मला माहिती आयोगाकडे जायचे आहे. |
| [ ] | `clips/mr/e53.wav` | outdoors | सीपीग्राम्सवरील माझी पेन्शनची तक्रार पुढे पाठवली असे सांगून बंद केली, पण काहीच झाले नाही. मला अपील करायचे आहे. |
| [ ] | `clips/mr/e55.wav` | outdoors | माझा जमिनीचा वाद जिल्हा न्यायालयात प्रलंबित आहे आणि सरकारने त्याचा निर्णय द्यावा अशी माझी इच्छा आहे. |

## Tamil (`ta`)

| Done | File | Condition | Sentence |
|---|---|---|---|
| [ ] | `clips/ta/e01.wav` | quiet room | என் அப்பா புதிய வங்கிக் கிளைக்கு மாறியதிலிருந்து மூன்று மாதங்களாக அவருடைய மத்திய அரசு ஓய்வூதியம் வரவில்லை. |
| [ ] | `clips/ta/e02.wav` | quiet room | நான் முன்பதிவு செய்த ரயில் ரத்து செய்யப்பட்டது, ஆறு வாரங்கள் ஆகியும் டிக்கெட் பணம் திரும்ப வரவில்லை. |
| [ ] | `clips/ta/e06.wav` | quiet room | நான் வேலைக்காக வேறு மாநிலத்துக்கு வந்திருக்கிறேன், இங்குள்ள ரேஷன் கடை ஒரே நாடு ஒரே ரேஷன் அட்டை திட்டத்தின் கீழ் என் அட்டையை ஏற்க மறுக்கிறது. |
| [ ] | `clips/ta/e08.wav` | quiet room | நான் கடந்த ஆண்டு நூறு நாள் வேலைத் திட்டத்தில் நாற்பது நாட்கள் வேலை செய்தேன், ஆனால் என் கூலி என் கணக்கில் வரவே இல்லை. |
| [ ] | `clips/ta/e10.wav` | quiet room | நான் இரண்டு ஆண்டுகளுக்கு முன் பிரதமர் வீட்டு வசதித் திட்டம் நகர்ப்புறத்தின் கீழ் வீட்டுக்கு விண்ணப்பித்தேன், இன்னும் நிலுவையில் என்றே காட்டுகிறது. |
| [ ] | `clips/ta/e11.wav` | quiet room | சிஜிஎச்எஸ் நல மையம் இரண்டு மாதங்களாக என் அப்பாவுக்கு அவருடைய வழக்கமான இதய மருந்துகளைத் தரவில்லை. |
| [ ] | `clips/ta/e19.wav` | quiet room | என் ரிட்டர்ன் பரிசீலிக்கப்பட்ட பிறகும், என் வருமான வரித் திருப்பிச் செலுத்தல் ஒரு வருடத்துக்கு மேலாக நிலுவையில் உள்ளது. |
| [ ] | `clips/ta/e20.wav` | quiet room | என் முதலாளி என் சம்பளத்திலிருந்து பிஎஃப் பிடித்தம் செய்தார், ஆனால் அந்தப் பணம் என் இபிஎஃப் கணக்கில் இல்லை. |
| [ ] | `clips/ta/e22.wav` | quiet room | கடைசி இரண்டு தவணைகளுக்குப் பிறகு பிஎம்-கிசான் தவணைகள் என் கணக்குக்கு வருவது நின்றுவிட்டது. |
| [ ] | `clips/ta/e24.wav` | quiet room | பாட்னாவில் எங்கள் தெருவில் தினமும் மாலையில் ஐந்து மணி நேரம் மின்சாரம் போய்விடுகிறது. |
| [ ] | `clips/ta/e32.wav` | fan or TV on | புனேவில் எங்கள் தெருவில் இரண்டு வாரங்களாகக் குப்பை அள்ளப்படவில்லை. |
| [ ] | `clips/ta/e34.wav` | fan or TV on | என் தம்பியை நேற்று ரயில்வே பாதுகாப்புப் படை காவலில் எடுத்தது, எந்த உத்தரவின் கீழ் அவர் வைக்கப்பட்டிருக்கிறார் என்று எங்களுக்குத் தெரிய வேண்டும். |
| [ ] | `clips/ta/e35.wav` | fan or TV on | என் கிராமத்துக்கு அருகில் நடந்த நெடுஞ்சாலைப் பழுதுபார்ப்புப் பணியின் ஒப்பந்தம் மற்றும் பணம் செலுத்திய விவரங்களின் நகல்கள் எனக்கு வேண்டும். |
| [ ] | `clips/ta/e39.wav` | fan or TV on | கடந்த மூன்று மாதங்களுக்கான எய்ம்ஸ் மருத்துவமனையின் இலவச மருந்துகளின் இருப்புப் பதிவேட்டைத் தயவுசெய்து வழங்கவும். |
| [ ] | `clips/ta/e42.wav` | fan or TV on | கடந்த ஆறு மாதங்களில் இலவச ரேஷன் திட்டத்தின் கீழ் எங்கள் மாநிலத்துக்கு எவ்வளவு தானியம் ஒதுக்கப்பட்டது என்று தயவுசெய்து தெரிவிக்கவும். |
| [ ] | `clips/ta/e47.wav` | fan or TV on | பெங்களூருவில் மாநகராட்சி கடந்த ஆண்டு அமைத்த சாலையின் செலவு விவரங்கள் எனக்கு வேண்டும். |
| [ ] | `clips/ta/e48.wav` | outdoors | நான் நாற்பது நாட்களுக்கு முன் ரயில்வேயிடம் ஆர்டிஐ மனு தாக்கல் செய்தேன், எந்தப் பதிலும் வரவில்லை, அதனால் மேல்முறையீடு செய்ய விரும்புகிறேன். |
| [ ] | `clips/ta/e51.wav` | outdoors | அஞ்சல் துறையிடம் நான் செய்த முதல் மேல்முறையீடு 45 நாட்களில் முடிவு செய்யப்படவில்லை, அதனால் தகவல் ஆணையத்திடம் செல்ல விரும்புகிறேன். |
| [ ] | `clips/ta/e53.wav` | outdoors | சிபிகிராம்ஸில் என் ஓய்வூதியப் புகார் வேறு இடத்துக்கு அனுப்பப்பட்டது என்று சொல்லி முடிக்கப்பட்டது, ஆனால் எதுவும் நடக்கவில்லை. நான் மேல்முறையீடு செய்ய விரும்புகிறேன். |
| [ ] | `clips/ta/e55.wav` | outdoors | என் நிலத் தகராறு மாவட்ட நீதிமன்றத்தில் நிலுவையில் உள்ளது, அதை அரசு முடிவு செய்ய வேண்டும் என்று விரும்புகிறேன். |
