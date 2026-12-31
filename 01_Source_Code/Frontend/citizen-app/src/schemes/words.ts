import type { AppLanguage } from "../i18n/translations";
import type { SchemeAbout } from "../api/client";

const en = {
  tab: "Schemes", profileTab: "Profile", listShort: "Complaints",
  title: "Government schemes", search: "Search: pension, house, farming", clear: "Clear the search",
  findTitle: "Which schemes fit you?", findText: "Answer a few short questions. You can skip any of them.",
  start: "Start", goOn: "Continue", change: "Change my answers", mayFit: "schemes may fit you", mayFitOne: "scheme may fit you", askHelper: "Ask the helper",
  likely: "May fit you", ask: "Check the details", no: "Does not seem to fit",
  all: "All", farming: "Farming", work: "Work", home: "Home", health: "Health", pension: "Pension", study: "Study",
  fitting: "May fit you", others: "Other schemes", nothing: "No scheme with these words. Ask the helper in your own words.",
  gives: "What you get", who: "Who can apply", how: "How to apply", official: "Open the official page", source: "Read the source",
  office: "This is a guide. The office decides in the end. Applying is free on the official pages.",
  checked: "Facts checked on", readAt: "Official pages last read on", pageChanged: "The official page has changed since our check. Read it before you apply.",
  newOnes: "New on the official lists", askThis: "Ask about this scheme",
  helper: "Scheme helper", helperHello: "Ask in your own words, for example:", examples: ["Is there a pension for my mother?", "Help to build a house", "A loan for my tailoring work"],
  thinking: "Looking it up…", askHere: "Ask about schemes", send: "Send", speak: "Speak", stopSpeak: "Send the recording", you: "You",
  skip: "Skip", next: "Next", done: "Show my schemes", of: "of", noneOf: "None of these", failed: "That did not work. Please try again.",
  profile: "Profile and settings", noNumber: "You are here without a number", noNumberText: "Your complaints can be seen on this device only, until you log out.",
  unchecked: "This number has not been checked with a code.", checkedNumber: "Number checked with a code",
  about: "About you", aboutText: "Only for finding schemes. Everything is optional.", notSaid: "Not said", edit: "Change",
  settings: "Settings", readAloud: "Read the helper's answers aloud", privacy: "Privacy",
  keep: "Keep my answers on this device", keepText: "When this is off, they are forgotten as soon as the app closes.",
  facts: [
    "Your answers about yourself stay on this device. The server uses them for a moment to find schemes and does not save them.",
    "The AI is never told your answers. It only learns which schemes may fit.",
    "What you type or say to a helper is read by an AI service. Phone and Aadhaar numbers that you type are taken out first.",
    "Officers never see what you ask about schemes.",
  ],
  forget: "Delete my answers", forgotten: "Your answers are deleted.", yourData: "Your data", download: "Download my data",
  downloadText: "Your complaints, this chat and your answers, in one file.", dataTitle: "My Takrarsathi data",
  help: "Help", emergency: "Emergency: call 112", prototype: "Takrarsathi is a prototype and not an official government service. Complaints here are not sent to a real office.",
  keepOn: "On", keepOff: "Off",
  q: { age: "How old are you?", gender: "Are you a woman or a man?", area: "Where do you live?", work: "What is your work?", home: "What is your home like?", income: "What does the family earn in a year?", bpl: "Is your family on the BPL (poverty line) list?", category: "Do you belong to a Scheduled Caste or are you Neo-Buddhist?", life: "Is any of this true for you?" },
  why: { category: "Some scholarships and the Ramai house scheme are only for these groups.", life: "Choose all that are true. Some pensions depend on it.", age: "In years" } as Partial<Record<keyof SchemeAbout, string>>,
  a: {
    woman: "Woman", man: "Man", other: "Other", village: "Village", town: "Town", farmer: "Farming, animals or fishing", vendor: "Street vendor", artisan: "Craft: tailor, carpenter…", student: "Student",
    own: "Own proper house", none: "No house or a temporary one", rent: "Rented", "21k": "Up to ₹21,000", "250k": "₹21,000 to ₹2.5 lakh", more: "More than ₹2.5 lakh", yes: "Yes", no: "No", sc: "Yes", notSc: "No",
    pregnant: "Pregnant or breastfeeding", small_child: "A child under two", widow: "Widow", disabled: "Disability", ill: "Serious illness", earner_lost: "The earner of the family has died",
  },
};
export type SchemeWords = typeof en;

const mr: SchemeWords = {
  tab: "योजना", profileTab: "प्रोफाइल", listShort: "तक्रारी",
  title: "सरकारी योजना", search: "शोधा: पेन्शन, घर, शेती", clear: "शोध पुसा",
  findTitle: "तुमच्यासाठी कोणत्या योजना?", findText: "काही छोटे प्रश्न. नको असेल तो प्रश्न सोडून द्या.",
  start: "सुरू करा", goOn: "पुढे चालू ठेवा", change: "माझी उत्तरं बदला", mayFit: "योजना तुम्हाला लागू पडू शकतात", mayFitOne: "योजना तुम्हाला लागू पडू शकते", askHelper: "मदतनीसाला विचारा",
  likely: "लागू पडू शकते", ask: "माहिती तपासा", no: "लागू पडत नाही असं दिसतं",
  all: "सर्व", farming: "शेती", work: "व्यवसाय", home: "घर", health: "आरोग्य", pension: "पेन्शन", study: "शिक्षण",
  fitting: "तुम्हाला लागू पडू शकतात", others: "इतर योजना", nothing: "या शब्दांची योजना सापडली नाही. तुमच्या शब्दांत मदतनीसाला विचारा.",
  gives: "काय मिळतं", who: "कोण अर्ज करू शकतं", how: "अर्ज कसा करायचा", official: "अधिकृत पान उघडा", source: "मूळ माहिती वाचा",
  office: "ही फक्त माहिती आहे. अंतिम निर्णय कार्यालयाचा असतो. अधिकृत पानांवर अर्ज मोफत असतो.",
  checked: "माहिती तपासली:", readAt: "अधिकृत पानं शेवटची वाचली:", pageChanged: "आमच्या तपासणीनंतर अधिकृत पान बदललं आहे. अर्ज करण्याआधी ते वाचा.",
  newOnes: "अधिकृत यादीत नवीन", askThis: "या योजनेबद्दल विचारा",
  helper: "योजना मदतनीस", helperHello: "तुमच्या शब्दांत विचारा, जसं की:", examples: ["माझ्या आईला पेन्शन मिळेल का?", "घर बांधायला मदत हवी", "शिलाई कामासाठी कर्ज"],
  thinking: "माहिती बघतो आहे…", askHere: "योजनांबद्दल विचारा", send: "पाठवा", speak: "बोला", stopSpeak: "रेकॉर्डिंग पाठवा", you: "तुम्ही",
  skip: "सोडून द्या", next: "पुढे", done: "माझ्या योजना दाखवा", of: "पैकी", noneOf: "यापैकी काही नाही", failed: "ते झालं नाही. पुन्हा प्रयत्न करा.",
  profile: "प्रोफाइल आणि सेटिंग्ज", noNumber: "तुम्ही नंबर न देता आला आहात", noNumberText: "लॉग आउट करेपर्यंत तुमच्या तक्रारी फक्त याच फोनवर दिसतात.",
  unchecked: "हा नंबर कोडने तपासलेला नाही.", checkedNumber: "नंबर कोडने तपासलेला आहे",
  about: "तुमच्याबद्दल", aboutText: "फक्त योजना शोधण्यासाठी. काहीही सांगणं बंधनकारक नाही.", notSaid: "सांगितलं नाही", edit: "बदला",
  settings: "सेटिंग्ज", readAloud: "मदतनीसाची उत्तरं मोठ्याने वाचा", privacy: "गोपनीयता",
  keep: "माझी उत्तरं या फोनवर ठेवा", keepText: "हे बंद असेल तर ॲप बंद होताच उत्तरं विसरली जातात.",
  facts: [
    "तुमच्याबद्दलची उत्तरं याच फोनवर राहतात. योजना शोधण्यासाठी सर्व्हर ती क्षणभर वापरतो आणि साठवत नाही.",
    "AI ला तुमची उत्तरं कधीच सांगितली जात नाहीत. कोणत्या योजना लागू पडू शकतात एवढंच त्याला कळतं.",
    "तुम्ही मदतनीसाला जे लिहिता किंवा बोलता ते AI सेवा वाचते. तुम्ही लिहिलेले फोन आणि आधार नंबर त्याआधी काढले जातात.",
    "योजनांबद्दल तुम्ही काय विचारता ते अधिकाऱ्यांना दिसत नाही.",
  ],
  forget: "माझी उत्तरं पुसा", forgotten: "तुमची उत्तरं पुसली.", yourData: "तुमची माहिती", download: "माझी माहिती डाउनलोड करा",
  downloadText: "तुमच्या तक्रारी, हे बोलणं आणि तुमची उत्तरं, एका फाईलमध्ये.", dataTitle: "माझी तक्रारसाथी माहिती",
  help: "मदत", emergency: "आणीबाणी: 112 वर फोन करा", prototype: "तक्रारसाथी हा नमुना प्रकल्प आहे, अधिकृत सरकारी सेवा नाही. इथल्या तक्रारी खऱ्या कार्यालयात जात नाहीत.",
  keepOn: "चालू", keepOff: "बंद",
  q: { age: "तुमचं वय किती?", gender: "तुम्ही महिला की पुरुष?", area: "तुम्ही कुठे राहता?", work: "तुम्ही काय काम करता?", home: "तुमचं घर कसं आहे?", income: "कुटुंबाचं वर्षाचं उत्पन्न किती?", bpl: "तुमचं कुटुंब दारिद्र्यरेषेच्या (BPL) यादीत आहे का?", category: "तुम्ही अनुसूचित जातीचे किंवा नवबौद्ध आहात का?", life: "यापैकी काही तुम्हाला लागू आहे का?" },
  why: { category: "काही शिष्यवृत्त्या आणि रमाई आवास योजना फक्त या गटांसाठी आहेत.", life: "लागू असेल ते सर्व निवडा. काही पेन्शन त्यावर ठरतात.", age: "वर्षांत" },
  a: {
    woman: "महिला", man: "पुरुष", other: "इतर", village: "गावात", town: "शहरात", farmer: "शेती, पशुपालन, मासेमारी", vendor: "फेरीवाला", artisan: "कारागीर: शिंपी, सुतार…", student: "विद्यार्थी",
    own: "स्वतःचं पक्कं घर", none: "घर नाही किंवा कच्चं घर", rent: "भाड्याचं घर", "21k": "₹21,000 पर्यंत", "250k": "₹21,000 ते ₹2.5 लाख", more: "₹2.5 लाखांपेक्षा जास्त", yes: "हो", no: "नाही", sc: "हो", notSc: "नाही",
    pregnant: "गरोदर किंवा स्तनदा माता", small_child: "दोन वर्षांखालील मूल", widow: "विधवा", disabled: "दिव्यांग", ill: "गंभीर आजार", earner_lost: "घरातील कमावत्याचा मृत्यू झाला",
  },
};

const hi: SchemeWords = {
  tab: "योजनाएँ", profileTab: "प्रोफ़ाइल", listShort: "शिकायतें",
  title: "सरकारी योजनाएँ", search: "खोजें: पेंशन, घर, खेती", clear: "खोज मिटाएँ",
  findTitle: "आपके लिए कौन सी योजनाएँ?", findText: "कुछ छोटे सवाल। जो न बताना हो, उसे छोड़ दें।",
  start: "शुरू करें", goOn: "आगे जारी रखें", change: "मेरे जवाब बदलें", mayFit: "योजनाएँ आप पर लागू हो सकती हैं", mayFitOne: "योजना आप पर लागू हो सकती है", askHelper: "सहायक से पूछें",
  likely: "लागू हो सकती है", ask: "जानकारी जाँचें", no: "लागू नहीं लगती",
  all: "सभी", farming: "खेती", work: "काम", home: "घर", health: "सेहत", pension: "पेंशन", study: "पढ़ाई",
  fitting: "आप पर लागू हो सकती हैं", others: "दूसरी योजनाएँ", nothing: "इन शब्दों की योजना नहीं मिली। अपने शब्दों में सहायक से पूछें।",
  gives: "क्या मिलता है", who: "कौन आवेदन कर सकता है", how: "आवेदन कैसे करें", official: "आधिकारिक पेज खोलें", source: "मूल जानकारी पढ़ें",
  office: "यह सिर्फ़ जानकारी है। आख़िरी फ़ैसला कार्यालय का होता है। आधिकारिक पेजों पर आवेदन मुफ़्त है।",
  checked: "जानकारी जाँची गई:", readAt: "आधिकारिक पेज पिछली बार पढ़े गए:", pageChanged: "हमारी जाँच के बाद आधिकारिक पेज बदला है। आवेदन से पहले उसे पढ़ें।",
  newOnes: "आधिकारिक सूची में नई", askThis: "इस योजना के बारे में पूछें",
  helper: "योजना सहायक", helperHello: "अपने शब्दों में पूछिए, जैसे:", examples: ["क्या मेरी माँ को पेंशन मिल सकती है?", "घर बनाने के लिए मदद चाहिए", "सिलाई के काम के लिए क़र्ज़"],
  thinking: "जानकारी देख रहा हूँ…", askHere: "योजनाओं के बारे में पूछें", send: "भेजें", speak: "बोलें", stopSpeak: "रिकॉर्डिंग भेजें", you: "आप",
  skip: "छोड़ दें", next: "आगे", done: "मेरी योजनाएँ दिखाएँ", of: "में से", noneOf: "इनमें से कुछ नहीं", failed: "यह नहीं हो पाया। फिर कोशिश करें।",
  profile: "प्रोफ़ाइल और सेटिंग्स", noNumber: "आप बिना नंबर के आए हैं", noNumberText: "लॉग आउट करने तक आपकी शिकायतें सिर्फ़ इसी फ़ोन पर दिखती हैं।",
  unchecked: "यह नंबर कोड से जाँचा नहीं गया है।", checkedNumber: "नंबर कोड से जाँचा गया है",
  about: "आपके बारे में", aboutText: "सिर्फ़ योजनाएँ खोजने के लिए। कुछ भी बताना ज़रूरी नहीं।", notSaid: "नहीं बताया", edit: "बदलें",
  settings: "सेटिंग्स", readAloud: "सहायक के जवाब पढ़कर सुनाएँ", privacy: "गोपनीयता",
  keep: "मेरे जवाब इस फ़ोन पर रखें", keepText: "यह बंद हो तो ऐप बंद होते ही जवाब भुला दिए जाते हैं।",
  facts: [
    "आपके बारे में जवाब इसी फ़ोन पर रहते हैं। योजनाएँ खोजने के लिए सर्वर उन्हें पल भर इस्तेमाल करता है और सहेजता नहीं।",
    "AI को आपके जवाब कभी नहीं बताए जाते। उसे सिर्फ़ यह पता चलता है कि कौन सी योजनाएँ लागू हो सकती हैं।",
    "आप सहायक को जो लिखते या बोलते हैं, उसे AI सेवा पढ़ती है। आपके लिखे फ़ोन और आधार नंबर उससे पहले हटा दिए जाते हैं।",
    "योजनाओं के बारे में आप क्या पूछते हैं, वह अधिकारियों को नहीं दिखता।",
  ],
  forget: "मेरे जवाब मिटाएँ", forgotten: "आपके जवाब मिटा दिए गए।", yourData: "आपका डेटा", download: "मेरा डेटा डाउनलोड करें",
  downloadText: "आपकी शिकायतें, यह बातचीत और आपके जवाब, एक फ़ाइल में।", dataTitle: "मेरा तक्रारसाथी डेटा",
  help: "मदद", emergency: "आपातकाल: 112 पर फ़ोन करें", prototype: "तक्रारसाथी एक नमूना प्रोजेक्ट है, आधिकारिक सरकारी सेवा नहीं। यहाँ की शिकायतें असली कार्यालय में नहीं जातीं।",
  keepOn: "चालू", keepOff: "बंद",
  q: { age: "आपकी उम्र कितनी है?", gender: "आप महिला हैं या पुरुष?", area: "आप कहाँ रहते हैं?", work: "आप क्या काम करते हैं?", home: "आपका घर कैसा है?", income: "परिवार की सालाना आय कितनी है?", bpl: "क्या आपका परिवार ग़रीबी रेखा (BPL) की सूची में है?", category: "क्या आप अनुसूचित जाति या नवबौद्ध हैं?", life: "क्या इनमें से कुछ आप पर लागू है?" },
  why: { category: "कुछ छात्रवृत्तियाँ और रमाई आवास योजना सिर्फ़ इन समूहों के लिए हैं।", life: "जो लागू हो, सब चुनें। कुछ पेंशन इसी पर तय होती हैं।", age: "साल में" },
  a: {
    woman: "महिला", man: "पुरुष", other: "अन्य", village: "गाँव में", town: "शहर में", farmer: "खेती, पशुपालन, मछली पालन", vendor: "रेहड़ी-पटरी विक्रेता", artisan: "कारीगर: दर्ज़ी, बढ़ई…", student: "विद्यार्थी",
    own: "अपना पक्का घर", none: "घर नहीं या कच्चा घर", rent: "किराए का घर", "21k": "₹21,000 तक", "250k": "₹21,000 से ₹2.5 लाख", more: "₹2.5 लाख से ज़्यादा", yes: "हाँ", no: "नहीं", sc: "हाँ", notSc: "नहीं",
    pregnant: "गर्भवती या दूध पिलाने वाली माँ", small_child: "दो साल से छोटा बच्चा", widow: "विधवा", disabled: "दिव्यांग", ill: "गंभीर बीमारी", earner_lost: "घर के कमाने वाले की मृत्यु हुई",
  },
};

export const SCHEME_WORDS: Record<AppLanguage, SchemeWords> = { en, mr, hi };

/** The order in which we ask. What decides most stands first. */
export const QUESTIONS = ["age", "work", "gender", "area", "home", "bpl", "income", "life", "category"] as const satisfies readonly (keyof SchemeAbout)[];
export const CHOICES = {
  gender: ["woman", "man", "other"], area: ["village", "town"], work: ["farmer", "vendor", "artisan", "student", "other"], home: ["own", "none", "rent"],
  income: ["21k", "250k", "more"], bpl: ["yes", "no"], category: ["sc", "other"], life: ["pregnant", "small_child", "widow", "disabled", "ill", "earner_lost"],
} as const;

export const choiceLabel = (field: keyof SchemeAbout, value: string, w: SchemeWords) => (field === "category" && value === "other" ? w.a.notSc : w.a[value as keyof SchemeWords["a"]]);

/** An answer in words, for the list on the profile. */
export function answerText(field: keyof SchemeAbout, about: SchemeAbout, w: SchemeWords): string {
  const value = about[field];
  if (value === undefined) return w.notSaid;
  if (Array.isArray(value)) return value.length ? value.map((one) => choiceLabel(field, one, w)).join(", ") : w.noneOf;
  return typeof value === "number" ? String(value) : choiceLabel(field, value, w);
}
