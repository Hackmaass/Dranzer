import { ApiError, type ErrorKind } from "../api/client";

export type AppLanguage = "en" | "mr" | "hi";

const en = {
  tagline: "Tell the district about a problem near you, and follow it until it is fixed.",
  mobile: "Mobile number",
  name: "Your name (if you like)",
  codeSent: "Enter the code sent to",
  code: "Code",
  changeNumber: "Change number",
  resend: "Send again",
  anonymous: "Continue without a number",
  wait: "Please wait…",
  offlineBanner: "The internet or the service is away right now.",
  serverAddress: "Server address",
  logOut: "Log out",
  language: "Language",

  listTab: "My complaints",
  back: "Back",

  recording: "Recording",
  stopPlay: "Stop",
  deleteItem: "Delete",
  micDenied: "The microphone is not allowed. Turn it on in settings, or type your complaint.",
  micFailed: "Recording did not work. Please type your complaint.",

  takePhoto: "Take a photo",
  choosePhoto: "Choose a photo",
  photoAsk: "What may happen with this photo?",
  photoAskNote: "The office that works on your complaint sees it. With a description, an AI service outside this app also looks at it once and writes down what it sees.",
  photoProof: "Attach as proof only",
  photoDescribe: "Let the AI describe it",
  photoRemove: "Remove",
  placeAsk: "This waited while the app was closed. You may be somewhere else now. Send the place where you are now?",
  placeSend: "Send this place",
  photoDenied: "Photos are not allowed. You can continue without one.",

  answerTitle: "The answer",
  stAnswered: "Answered, please check",
  sayAnswered: "Did this answer help you?",
  sayAccepted: "You said that the answer helped.",
  yesAnswered: "Yes, it helped",
  notAnswered: "No, ask an officer",

  listen: "Listen",
  noVoice: "Voice is not available on this phone.",

  sentNumber: "Complaint number",

  listTitle: "My complaints",
  emptyTitle: "No complaints yet",
  emptyText: "When you send a complaint, its progress appears here.",
  retry: "Try again",
  updating: "Updating…",

  stReceived: "Received",
  stWorking: "Being fixed",
  stFixed: "Fixed, please check",
  stClosed: "Closed",
  stReopened: "Reopened",
  sayReceived: "An officer is checking your complaint.",
  sayWorking: "The department is working on it.",
  sayFixed: "The department says it is fixed. Is it?",
  sayClosed: "You confirmed that it is fixed.",
  sayReopened: "You said it is not fixed. An officer is checking again.",
  targetDate: "Target date",
  late: "This is past its target date. A senior officer has been told.",
  sentOn: "Sent on",
  department: "Department",
  privacy: "Your identity is hidden from officers.",
  photoBefore: "Your photo",
  photoAfter: "Photo after the repair",
  photoMissing: "The photo could not be shown.",
  whatWasDone: "What was done",
  yesFixed: "Yes, it is fixed",
  notFixed: "No, it is not fixed",
  whyNot: "What is still wrong?",
  reopen: "Reopen complaint",
  cancel: "Cancel",
  thanks: "Thank you. The complaint is closed.",
  reopened: "The complaint is open again.",
  needReason: "Write what is still wrong.",
  appeal: "Appeal to a higher officer",
  appealReasons: { not_done: "Work not done", partly: "Only partly fixed", wrong_note: "The officer's note is wrong", came_back: "The problem came back" },
  appealNote: "More about it, if you like",
  needChoice: "Choose what is still wrong.",
  appealWith: "Your appeal is with the {who}. Answer by {when}.",
  appealLevels: { department_officer: "department", grievance_officer: "Supervisor", district_head: "District head" },
  howDecided: "How the AI read this complaint",

  errOffline: "No connection. Check your internet and try again.",
  errGeneric: "Something went wrong. Please try again.",
  errSession: "Please sign in again.",
  errCode: "That code is wrong or has expired. Check it, or ask for a new one.",
  errPhone: "Check the mobile number. It should have 10 digits.",
  errTooMany: "Too many tries. Please wait a few minutes and try again.",
  errPhoto: "This photo cannot be used. Choose a JPG, PNG or WebP photo smaller than 10 MB, or remove it.",
  errChanged: "This complaint has just changed. Go back and open it again.",

  common: "Is it one of these?",
  today: "Today",
  lastDay: "last day",
  dayLeft: "day left",
  daysLeft: "days left",
  dayLate: "day late",
  daysLate: "days late",
  stepFixed: "Fixed",
  stepConfirm: "You confirm",
  signInTitle: "Tell us about a problem",
  startHint: "An officer can call this number if something is not clear.",
  anonymousNote: "Your name and number are not asked. You can follow your complaint on this phone until you log out.",
  anonymousNoteComputer: "On a computer: until you close the page.",
  go: "Continue",
  typeHere: "Type here",
  speak: "Speak",
  sendVoice: "Send",
  photo: "Photo",
  talk: "Talk with me",
  talkStop: "Stop talking",
  listening: "I am listening. Please speak.",
  thinking: "One moment…",
  oneMoment: "One moment, please.", // The same as "moment" in data/chat_words.json: this sound is stored.
  speaking: "Listen…",
  waiting: "No internet. This will be sent by itself.",
  waitingSaved: "No internet. This is saved here. It is sent by itself when you are online and this app is open.",
  remindedOn: "Last reminder: {date}",
  remindDetail: "The office has a question for you. Please answer it in the chat.",
  remindFixed: "Please tell us if it is fixed. We are waiting for your answer.",
  notSent: "This was not sent.",
  again: "Try again",
  locating: "Finding your place…",
  voiceMessage: "Voice message",
  cardWhat: "Problem",
  cardKind: "Type (our guess)",
  cardPlace: "Place",
  cardSince: "Since",
  cardUrgency: "Urgency",
  urgencyLOW: "Low",
  urgencyMEDIUM: "Medium",
  urgencyHIGH: "High",
  urgencyCRITICAL: "Very high",
  cardMissing: "Not told yet",
  missing_place: "The exact place",
  missing_since: "Since when",
  cardSent: "The office reads",
  cardPhoto: "Photo",
  cardPhotoYes: "Added",
  cardName: "Your name",
  cardNameHidden: "Hidden from officers",
  more: "Menu",
  seeMore: "See more",
  eraseChat: "Delete this chat",
  eraseNote: "Only this chat is deleted. Your complaints stay with the officers.",
  logOutNote: "After you log out you cannot see your complaints here again.",
  logOutUnsent: "A message has not been sent yet. If you log out now, it is deleted.",
  backToChat: "Back to the chat",
  chatTab: "Chat",
  yourTurn: "Your answer is needed",
  notDone: "Not done yet",
  newComplaint: "Tell about a problem",
};

export type Strings = typeof en;

const mr: Strings = {
  tagline: "तुमच्या जवळची समस्या जिल्हा प्रशासनाला सांगा आणि ती सुटेपर्यंत माहिती मिळवा.",
  mobile: "मोबाईल नंबर",
  name: "तुमचं नाव (हवं तर)",
  codeSent: "या नंबरवर पाठवलेला कोड लिहा:",
  code: "कोड",
  changeNumber: "नंबर बदला",
  resend: "पुन्हा पाठवा",
  anonymous: "नंबर न देता पुढे जा",
  wait: "कृपया थांबा…",
  offlineBanner: "सध्या इंटरनेट किंवा सेवा बंद आहे.",
  serverAddress: "सर्व्हरचा पत्ता",
  logOut: "लॉग आउट",
  language: "भाषा",

  listTab: "माझ्या तक्रारी",
  back: "मागे",

  recording: "रेकॉर्डिंग सुरू आहे",
  stopPlay: "थांबवा",
  deleteItem: "काढून टाका",
  micDenied: "मायक्रोफोनची परवानगी नाही. सेटिंगमध्ये परवानगी द्या किंवा तक्रार लिहा.",
  micFailed: "रेकॉर्डिंग झाले नाही. कृपया तक्रार लिहा.",

  takePhoto: "फोटो काढा",
  choosePhoto: "फोटो निवडा",
  photoAsk: "या फोटोचं काय करायचं?",
  photoAskNote: "तुमच्या तक्रारीवर काम करणारं कार्यालय हा फोटो पाहील. वर्णन हवं असेल तर बाहेरची AI सेवाही तो एकदा पाहून काय दिसतंय ते लिहील.",
  photoProof: "फक्त पुरावा म्हणून जोडा",
  photoDescribe: "AI ला वर्णन करू द्या",
  photoRemove: "काढून टाका",
  placeAsk: "ॲप बंद असताना हे थांबलं होतं. आता तुम्ही दुसरीकडे असाल. आत्ता आहात ते ठिकाण पाठवायचं का?",
  placeSend: "हे ठिकाण पाठवा",
  photoDenied: "फोटोची परवानगी नाही. फोटोशिवाय पुढे जाऊ शकता.",

  answerTitle: "उत्तर",
  stAnswered: "उत्तर दिलंय, बघा",
  sayAnswered: "या उत्तराचा उपयोग झाला का?",
  sayAccepted: "उत्तराचा उपयोग झाला, असं तुम्ही सांगितलंत.",
  yesAnswered: "हो, उपयोग झाला",
  notAnswered: "नाही, अधिकाऱ्यांना विचारा",

  listen: "ऐका",
  noVoice: "या फोनवर आवाज उपलब्ध नाही.",

  sentNumber: "तक्रार क्रमांक",

  listTitle: "माझ्या तक्रारी",
  emptyTitle: "अजून एकही तक्रार नाही",
  emptyText: "तुम्ही तक्रार पाठवल्यावर तिची प्रगती येथे दिसेल.",
  retry: "पुन्हा प्रयत्न करा",
  updating: "अपडेट होत आहे…",

  stReceived: "मिळाली",
  stWorking: "काम सुरू आहे",
  stFixed: "काम झाले, कृपया तपासा",
  stClosed: "बंद",
  stReopened: "पुन्हा उघडली",
  sayReceived: "अधिकारी तुमची तक्रार तपासत आहेत.",
  sayWorking: "विभाग यावर काम करत आहे.",
  sayFixed: "विभागाच्या मते काम झाले आहे. खरेच झाले का?",
  sayClosed: "काम झाल्याचे तुम्ही मान्य केले आहे.",
  sayReopened: "काम झाले नाही असे तुम्ही सांगितले. अधिकारी पुन्हा तपासत आहेत.",
  targetDate: "अपेक्षित तारीख",
  late: "अपेक्षित तारीख उलटून गेली आहे. वरिष्ठ अधिकाऱ्यांना कळवले आहे.",
  sentOn: "पाठवल्याची तारीख",
  department: "विभाग",
  privacy: "तुमची ओळख अधिकाऱ्यांपासून लपवलेली आहे.",
  photoBefore: "तुमचा फोटो",
  photoAfter: "दुरुस्तीनंतरचा फोटो",
  photoMissing: "फोटो दाखवता आला नाही.",
  whatWasDone: "काय काम केले",
  yesFixed: "हो, काम झाले",
  notFixed: "नाही, काम झाले नाही",
  whyNot: "अजून काय समस्या आहे?",
  reopen: "तक्रार पुन्हा उघडा",
  cancel: "रद्द करा",
  thanks: "धन्यवाद. तक्रार बंद केली आहे.",
  reopened: "तक्रार पुन्हा उघडली आहे.",
  needReason: "अजून काय समस्या आहे ते लिहा.",
  appeal: "वरच्या अधिकाऱ्यांकडे अपील करा",
  appealReasons: { not_done: "काम झालेच नाही", partly: "काम अर्धवट झाले", wrong_note: "अधिकाऱ्यांची नोंद चुकीची आहे", came_back: "समस्या पुन्हा आली" },
  appealNote: "आणखी काही सांगायचे असल्यास लिहा",
  needChoice: "अजून काय समस्या आहे ते निवडा.",
  appealWith: "तुमचे अपील आता यांच्याकडे आहे: {who}. उत्तर {when} पर्यंत.",
  appealLevels: { department_officer: "विभाग", grievance_officer: "पर्यवेक्षक", district_head: "जिल्हा प्रमुख" },
  howDecided: "AI ने ही तक्रार कशी वाचली",

  errOffline: "इंटरनेट नाही. कनेक्शन तपासा आणि पुन्हा प्रयत्न करा.",
  errGeneric: "काहीतरी चुकले. कृपया पुन्हा प्रयत्न करा.",
  errSession: "कृपया पुन्हा साइन इन करा.",
  errCode: "कोड चुकीचा आहे किंवा त्याची मुदत संपली आहे. कोड तपासा किंवा नवीन कोड मागवा.",
  errPhone: "मोबाईल नंबर तपासा. तो 10 अंकी असावा.",
  errTooMany: "खूप वेळा प्रयत्न झाले. काही मिनिटे थांबून पुन्हा प्रयत्न करा.",
  errPhoto: "हा फोटो वापरता येत नाही. 10 MB पेक्षा लहान JPG, PNG किंवा WebP फोटो निवडा किंवा फोटो काढून टाका.",
  errChanged: "ही तक्रार नुकतीच बदलली आहे. मागे जाऊन ती पुन्हा उघडा.",

  common: "यापैकी काही आहे का?",
  today: "आज",
  lastDay: "शेवटचा दिवस",
  dayLeft: "दिवस बाकी",
  daysLeft: "दिवस बाकी",
  dayLate: "दिवस उशीर",
  daysLate: "दिवस उशीर",
  stepFixed: "काम झालं",
  stepConfirm: "तुमचा होकार",
  signInTitle: "तुमची समस्या सांगा",
  startHint: "काही कळलं नाही तर अधिकारी या नंबरवर फोन करू शकतात.",
  anonymousNote: "तुमचं नाव किंवा नंबर विचारला जात नाही. लॉग आउट करेपर्यंत तुम्ही या फोनवर तक्रार पाहू शकता.",
  anonymousNoteComputer: "संगणकावर: पान बंद करेपर्यंत.",
  go: "पुढे जा",
  typeHere: "इथे लिहा",
  speak: "बोलून सांगा",
  sendVoice: "पाठवा",
  photo: "फोटो",
  talk: "माझ्याशी बोला",
  talkStop: "बोलणं थांबवा",
  listening: "मी ऐकतोय. बोला.",
  thinking: "एक मिनिट…",
  oneMoment: "एक मिनिट हं, बघतो.",
  speaking: "ऐका…",
  waiting: "इंटरनेट नाही. आल्यावर हे आपोआप जाईल.",
  waitingSaved: "इंटरनेट नाही. हे इथे जपून ठेवलं आहे. इंटरनेट आल्यावर ॲप उघडं असेल तेव्हा ते आपोआप पाठवलं जाईल.",
  remindedOn: "शेवटची आठवण: {date}",
  remindDetail: "कार्यालयाचा तुम्हाला एक प्रश्न आहे. कृपया चॅटमध्ये उत्तर द्या.",
  remindFixed: "काम झालं का ते कृपया सांगा. आम्ही तुमच्या उत्तराची वाट बघतो आहोत.",
  notSent: "हे पाठवता आलं नाही.",
  again: "पुन्हा पाठवा",
  locating: "तुमचं ठिकाण शोधतोय…",
  voiceMessage: "आवाजातला निरोप",
  cardWhat: "समस्या",
  cardKind: "प्रकार (आमचा अंदाज)",
  cardPlace: "ठिकाण",
  cardSince: "कधीपासून",
  cardUrgency: "किती तातडीचं",
  urgencyLOW: "कमी",
  urgencyMEDIUM: "मध्यम",
  urgencyHIGH: "जास्त",
  urgencyCRITICAL: "खूप जास्त",
  cardMissing: "अजून सांगितलं नाही",
  missing_place: "नेमकी जागा",
  missing_since: "कधीपासून",
  cardSent: "कार्यालय हे वाचेल",
  cardPhoto: "फोटो",
  cardPhotoYes: "जोडला आहे",
  cardName: "तुमचं नाव",
  cardNameHidden: "अधिकाऱ्यांना दिसणार नाही",
  more: "मेनू",
  seeMore: "अधिक पाहा",
  eraseChat: "हे बोलणं पुसून टाका",
  eraseNote: "फक्त हे बोलणं पुसलं जाईल. तुमच्या तक्रारी अधिकाऱ्यांकडे राहतील.",
  logOutNote: "लॉग आउट केल्यावर तुमच्या तक्रारी इथे पुन्हा दिसणार नाहीत.",
  logOutUnsent: "एक संदेश अजून पाठवलेला नाही. आता लॉग आउट केलंत तर तो पुसला जाईल.",
  backToChat: "चॅटवर परत",
  chatTab: "चॅट",
  yourTurn: "तुमचं उत्तर हवं आहे",
  notDone: "अजून बाकी",
  newComplaint: "समस्या सांगा",
};

const hi: Strings = {
  tagline: "अपने आसपास की समस्या ज़िला प्रशासन को बताएं और हल होने तक जानकारी पाएं.",
  mobile: "मोबाइल नंबर",
  name: "आपका नाम (चाहें तो)",
  codeSent: "इस नंबर पर भेजा गया कोड लिखें:",
  code: "कोड",
  changeNumber: "नंबर बदलें",
  resend: "फिर से भेजें",
  anonymous: "नंबर दिए बिना आगे बढ़ें",
  wait: "कृपया रुकें…",
  offlineBanner: "अभी इंटरनेट या सेवा बंद है।",
  serverAddress: "सर्वर का पता",
  logOut: "लॉग आउट",
  language: "भाषा",

  listTab: "मेरी शिकायतें",
  back: "पीछे",

  recording: "रिकॉर्डिंग चालू है",
  stopPlay: "रोकें",
  deleteItem: "हटाएं",
  micDenied: "माइक्रोफ़ोन की अनुमति नहीं है. सेटिंग में अनुमति दें या शिकायत लिखें.",
  micFailed: "रिकॉर्डिंग नहीं हुई. कृपया शिकायत लिखें.",

  takePhoto: "फ़ोटो लें",
  choosePhoto: "फ़ोटो चुनें",
  photoAsk: "इस फ़ोटो का क्या करना है?",
  photoAskNote: "आपकी शिकायत पर काम करने वाला दफ़्तर इसे देखेगा. वर्णन चाहिए तो बाहर की एक AI सेवा भी इसे एक बार देखकर लिखेगी कि क्या दिख रहा है.",
  photoProof: "सिर्फ़ सबूत के तौर पर जोड़ें",
  photoDescribe: "AI को वर्णन करने दें",
  photoRemove: "हटाएँ",
  placeAsk: "ऐप बंद रहते यह रुका था. अब आप कहीं और हो सकते हैं. अभी जहाँ हैं, वह जगह भेजें?",
  placeSend: "यह जगह भेजें",
  photoDenied: "फ़ोटो की अनुमति नहीं है. आप बिना फ़ोटो के आगे बढ़ सकते हैं.",

  answerTitle: "जवाब",
  stAnswered: "जवाब दिया है, देख लीजिए",
  sayAnswered: "क्या इस जवाब से मदद मिली?",
  sayAccepted: "आपने बताया कि इस जवाब से मदद मिली।",
  yesAnswered: "हाँ, मदद मिली",
  notAnswered: "नहीं, अधिकारी से पूछिए",

  listen: "सुनें",
  noVoice: "इस फ़ोन पर आवाज़ उपलब्ध नहीं है.",

  sentNumber: "शिकायत नंबर",

  listTitle: "मेरी शिकायतें",
  emptyTitle: "अभी कोई शिकायत नहीं है",
  emptyText: "शिकायत भेजने के बाद उसकी प्रगति यहां दिखेगी.",
  retry: "फिर कोशिश करें",
  updating: "अपडेट हो रहा है…",

  stReceived: "मिल गई",
  stWorking: "काम चल रहा है",
  stFixed: "काम हुआ, कृपया जांचें",
  stClosed: "बंद",
  stReopened: "फिर से खुली",
  sayReceived: "अधिकारी आपकी शिकायत की जांच कर रहे हैं.",
  sayWorking: "विभाग इस पर काम कर रहा है.",
  sayFixed: "विभाग का कहना है कि काम हो गया. क्या सच में हुआ?",
  sayClosed: "आपने माना है कि काम हो गया.",
  sayReopened: "आपने बताया कि काम नहीं हुआ. अधिकारी फिर से जांच रहे हैं.",
  targetDate: "अनुमानित तारीख",
  late: "अनुमानित तारीख निकल चुकी है. वरिष्ठ अधिकारी को बता दिया गया है.",
  sentOn: "भेजने की तारीख",
  department: "विभाग",
  privacy: "आपकी पहचान अधिकारियों से छिपी हुई है.",
  photoBefore: "आपकी फ़ोटो",
  photoAfter: "मरम्मत के बाद की फ़ोटो",
  photoMissing: "फ़ोटो नहीं दिखाई जा सकी.",
  whatWasDone: "क्या काम हुआ",
  yesFixed: "हां, काम हो गया",
  notFixed: "नहीं, काम नहीं हुआ",
  whyNot: "अभी क्या समस्या है?",
  reopen: "शिकायत फिर से खोलें",
  cancel: "रद्द करें",
  thanks: "धन्यवाद. शिकायत बंद कर दी गई है.",
  reopened: "शिकायत फिर से खुल गई है.",
  needReason: "लिखें कि अभी क्या समस्या है.",
  appeal: "बड़े अधिकारी से अपील करें",
  appealReasons: { not_done: "काम हुआ ही नहीं", partly: "काम अधूरा हुआ", wrong_note: "अधिकारी का नोट गलत है", came_back: "समस्या फिर से आ गई" },
  appealNote: "और कुछ बताना हो तो लिखें",
  needChoice: "अभी क्या समस्या है, वह चुनें।",
  appealWith: "आपकी अपील अब इनके पास है: {who}। जवाब {when} तक।",
  appealLevels: { department_officer: "विभाग", grievance_officer: "पर्यवेक्षक", district_head: "जिला प्रमुख" },
  howDecided: "AI ने यह शिकायत कैसे पढ़ी",

  errOffline: "इंटरनेट नहीं है. कनेक्शन जांचें और फिर कोशिश करें.",
  errGeneric: "कुछ गड़बड़ हुई. कृपया फिर कोशिश करें.",
  errSession: "कृपया फिर से साइन इन करें.",
  errCode: "कोड गलत है या उसका समय खत्म हो गया है. कोड जांचें या नया कोड मंगाएं.",
  errPhone: "मोबाइल नंबर जांचें. इसमें 10 अंक होने चाहिए.",
  errTooMany: "बहुत बार कोशिश हुई. कुछ मिनट रुककर फिर कोशिश करें.",
  errPhoto: "यह फ़ोटो इस्तेमाल नहीं हो सकती. 10 MB से छोटी JPG, PNG या WebP फ़ोटो चुनें या फ़ोटो हटाएं.",
  errChanged: "यह शिकायत अभी-अभी बदली है. पीछे जाकर इसे फिर से खोलें.",

  common: "क्या इनमें से कुछ है?",
  today: "आज",
  lastDay: "आख़िरी दिन",
  dayLeft: "दिन बाकी",
  daysLeft: "दिन बाकी",
  dayLate: "दिन की देरी",
  daysLate: "दिन की देरी",
  stepFixed: "काम हुआ",
  stepConfirm: "आपकी हाँ",
  signInTitle: "अपनी समस्या बताइए",
  startHint: "कुछ साफ़ न हो तो अधिकारी इस नंबर पर फ़ोन कर सकते हैं।",
  anonymousNote: "आपका नाम या नंबर नहीं पूछा जाता। लॉग आउट करने तक आप इस फ़ोन पर शिकायत देख सकते हैं।",
  anonymousNoteComputer: "कंप्यूटर पर: पेज बंद करने तक।",
  go: "आगे बढ़ें",
  typeHere: "यहाँ लिखें",
  speak: "बोलकर बताइए",
  sendVoice: "भेजें",
  photo: "फ़ोटो",
  talk: "मुझसे बात करें",
  talkStop: "बातचीत बंद करें",
  listening: "मैं सुन रहा हूँ। बोलिए।",
  thinking: "एक मिनट…",
  oneMoment: "एक मिनट, देखता हूँ।",
  speaking: "सुनिए…",
  waiting: "इंटरनेट नहीं है। आने पर यह अपने आप चला जाएगा।",
  waitingSaved: "इंटरनेट नहीं है। यह यहाँ सुरक्षित रखा है। इंटरनेट आने पर, ऐप खुला होगा तब यह अपने आप भेजा जाएगा।",
  remindedOn: "पिछली बार याद दिलाया: {date}",
  remindDetail: "कार्यालय का आपसे एक सवाल है। कृपया चैट में जवाब दीजिए।",
  remindFixed: "कृपया बताइए कि काम हुआ या नहीं। हम आपके जवाब का इंतज़ार कर रहे हैं।",
  notSent: "यह नहीं भेजा जा सका।",
  again: "फिर भेजें",
  locating: "आपकी जगह ढूँढ रहे हैं…",
  voiceMessage: "आवाज़ का संदेश",
  cardWhat: "समस्या",
  cardKind: "किस तरह की (हमारा अंदाज़ा)",
  cardPlace: "जगह",
  cardSince: "कब से",
  cardUrgency: "कितनी जल्दी ज़रूरी",
  urgencyLOW: "कम",
  urgencyMEDIUM: "मध्यम",
  urgencyHIGH: "ज़्यादा",
  urgencyCRITICAL: "बहुत ज़्यादा",
  cardMissing: "अभी नहीं बताया",
  missing_place: "सही जगह",
  missing_since: "कब से",
  cardSent: "दफ़्तर यह पढ़ेगा",
  cardPhoto: "फ़ोटो",
  cardPhotoYes: "जोड़ी गई",
  cardName: "आपका नाम",
  cardNameHidden: "अधिकारियों को नहीं दिखेगा",
  more: "मेनू",
  seeMore: "और देखें",
  eraseChat: "यह बातचीत मिटाएँ",
  eraseNote: "सिर्फ़ यह बातचीत मिटेगी। आपकी शिकायतें अधिकारियों के पास रहेंगी।",
  logOutNote: "लॉग आउट करने के बाद आपकी शिकायतें यहाँ फिर नहीं दिखेंगी।",
  logOutUnsent: "एक संदेश अभी भेजा नहीं गया है। अभी लॉग आउट करेंगे तो वह मिट जाएगा।",
  backToChat: "चैट पर वापस",
  chatTab: "चैट",
  yourTurn: "आपका जवाब चाहिए",
  notDone: "अभी बाकी",
  newComplaint: "समस्या बताइए",
};

export const TRANSLATIONS: Record<AppLanguage, Strings> = { en, mr, hi };

export type ProblemName = "water" | "light" | "road" | "garbage" | "drain" | "power";

/** The problems people report most: [the words on the button, the sentence it says]. The free word rules know every sentence. */
export const PROBLEMS: Record<ProblemName, Record<AppLanguage, [string, string]>> = {
  water: {
    en: ["No water", "There is no water in the tap"],
    mr: ["पाणी येत नाही", "नळाला पाणी येत नाही"],
    hi: ["पानी नहीं आ रहा", "नल में पानी नहीं आ रहा है"],
  },
  light: {
    en: ["Street light off", "The street light is off"],
    mr: ["रस्त्यावरचा दिवा बंद", "रस्त्यावरचा दिवा बंद आहे"],
    hi: ["सड़क की लाइट बंद", "सड़क की लाइट बंद है"],
  },
  road: {
    en: ["Potholes", "There are potholes in the road"],
    mr: ["रस्त्यावर खड्डे", "रस्त्यावर खड्डे पडले आहेत"],
    hi: ["सड़क पर गड्ढे", "सड़क पर गड्ढे हैं"],
  },
  garbage: {
    en: ["Garbage", "The garbage is not collected"],
    mr: ["कचरा उचलला नाही", "कचरा उचलला जात नाही"],
    hi: ["कचरा नहीं उठा", "कचरा नहीं उठाया जा रहा है"],
  },
  drain: {
    en: ["Blocked drain", "The drain is blocked"],
    mr: ["तुंबलेली गटार", "गटार तुंबली आहे"],
    hi: ["जाम नाली", "नाली जाम है"],
  },
  power: {
    en: ["Open electric wire", "An electric wire is hanging open"],
    mr: ["उघडी वीजतार", "विजेची तार उघडी लोंबकळत आहे"],
    hi: ["खुला बिजली का तार", "बिजली का तार खुला लटक रहा है"],
  },
};

/** [Marathi, Hindi]. English comes from the server. */
const CATEGORY: Record<string, [string, string]> = {
  C001: ["खड्डे / खराब रस्ते", "गड्ढे / खराब सड़क"],
  C002: ["पदपथाचे नुकसान", "टूटा फुटपाथ"],
  C003: ["पाईपलाईन गळती", "पाइपलाइन लीक"],
  C004: ["अनियमित पाणीपुरवठा", "अनियमित पानी की आपूर्ति"],
  C005: ["पाण्याच्या गुणवत्तेची समस्या", "पानी की गुणवत्ता की समस्या"],
  C006: ["कचरा उचलला नाही", "कचरा नहीं उठाया गया"],
  C007: ["उघड्यावर कचरा", "खुले में कचरा"],
  C008: ["तुंबलेली गटारे", "जाम नाली"],
  C009: ["बंद पथदिवा", "बंद स्ट्रीट लाइट"],
  C010: ["उघडी वीजतार / विजेचा धोका", "खुला बिजली तार / बिजली का खतरा"],
  C011: ["सार्वजनिक आरोग्य केंद्रातील सुविधा", "सार्वजनिक स्वास्थ्य केंद्र की सुविधा"],
  C012: ["सार्वजनिक ठिकाणी धोकादायक अस्वच्छता", "सार्वजनिक जगह पर खतरनाक गंदगी"],
  C013: ["दाखला किंवा नोंदीला उशीर", "प्रमाणपत्र या रिकॉर्ड में देरी"],
  C014: ["जमीन नोंद दुरुस्ती", "भूमि रिकॉर्ड में सुधार"],
  C015: ["ग्रामपंचायत सेवेची समस्या", "ग्राम पंचायत सेवा की समस्या"],
  C016: ["उद्यान किंवा सार्वजनिक जागेची देखभाल", "पार्क या सार्वजनिक जगह का रखरखाव"],
  C017: ["महिला सुरक्षा / छळ", "महिला सुरक्षा / उत्पीड़न"],
  C018: ["बाल सुरक्षा", "बाल सुरक्षा"],
  C019: ["कल्याण योजनेच्या अर्जाला उशीर", "कल्याण योजना के आवेदन में देरी"],
  C020: ["सरकारी शाळेतील सुविधा", "सरकारी स्कूल की सुविधा"],
  C021: ["बस थांबा / सार्वजनिक वाहतूक सुविधा", "बस स्टॉप / सार्वजनिक परिवहन सुविधा"],
  C022: ["कृषी विस्तार सेवेची मागणी", "कृषि विस्तार सेवा का अनुरोध"],
  C023: ["सिंचन / कालवा देखभाल", "सिंचाई / नहर का रखरखाव"],
  C024: ["पशुवैद्यकीय सेवा", "पशु चिकित्सा सेवा"],
  C025: ["रेशन दुकानाची तक्रार", "राशन दुकान की शिकायत"],
  C026: ["धमकी / तातडीचा सार्वजनिक धोका", "धमकी / तत्काल सार्वजनिक खतरा"],
  C027: ["पूर / वादळाचे नुकसान", "बाढ़ / तूफ़ान से नुकसान"],
  C028: ["तक्रार चुकीच्या विभागाकडे गेली", "शिकायत गलत विभाग में गई"],
  C029: ["वारंवार न सुटलेली समस्या", "बार-बार अनसुलझी समस्या"],
  C030: ["गोपनीय वैद्यकीय सेवेची समस्या", "गोपनीय चिकित्सा सेवा की समस्या"],
  C031: ["पुलाचा कठडा तुटला", "पुल की रेलिंग टूटी"],
  C032: ["पाण्याचा टँकर आला नाही", "पानी का टैंकर नहीं आया"],
  C033: ["गटार ओसंडून वाहते", "सीवर उफन रहा है"],
  C034: ["झाड पडले", "पेड़ गिरा"],
  C035: ["दिव्यांगांना जाता न येणारी सार्वजनिक इमारत", "दिव्यांगों के लिए पहुँच से बाहर सार्वजनिक भवन"],
  C036: ["वैद्यकीय कचरा टाकला", "मेडिकल कचरा फेंका गया"],
  C037: ["पोर्टलवरील माहिती उघड झाली", "पोर्टल की जानकारी उजागर हुई"],
  C038: ["वाहतूक सिग्नल खराब", "ट्रैफिक सिग्नल खराब"],
  C039: ["पीक पाहणीला उशीर", "फसल सर्वे में देरी"],
  C040: ["शालेय पोषण आहार", "स्कूल का भोजन"],
  C041: ["मोरी कोसळली", "पुलिया धंसी"],
  C042: ["सार्वजनिक नळ तुटला", "सार्वजनिक नल टूटा"],
  C043: ["मॅनहोलचे झाकण नाही", "मैनहोल का ढक्कन गायब"],
  C044: ["झाडाची धोकादायक फांदी", "पेड़ की खतरनाक डाल"],
  C045: ["लिफ्ट बंद", "लिफ्ट बंद"],
  C046: ["दवाखान्यातील शीतगृह", "क्लिनिक का कोल्ड स्टोरेज"],
  C047: ["खाते उघडत नाही", "खाता नहीं खुल रहा"],
  C048: ["पुसट झालेले झेब्रा क्रॉसिंग", "मिटी हुई ज़ेब्रा क्रॉसिंग"],
  C049: ["शिधापत्रिका दुरुस्ती", "राशन कार्ड सुधार"],
  C050: ["बस मार्ग बंद", "बस मार्ग बंद"],
  C051: ["रस्त्याचे खोदकाम उघडे ठेवले", "सड़क की खुदाई खुली छोड़ी"],
  C052: ["पाणी मीटरची गळती", "पानी के मीटर से रिसाव"],
  C053: ["नाल्याचे पाणी उलटे येते", "नाली का पानी वापस आता है"],
  C054: ["उद्यानातील अतिक्रमण", "पार्क में अतिक्रमण"],
  C055: ["दृष्टिहीनांसाठी स्पर्श मार्ग नाही", "दृष्टिहीनों के लिए स्पर्श पथ नहीं"],
  C056: ["लसीकरण शिबिराला उशीर", "टीकाकरण शिविर में देरी"],
  C057: ["पैसे भरल्याची पावती मिळाली नाही", "भुगतान की रसीद नहीं मिली"],
  C058: ["सायकल मार्गात अडथळा", "साइकिल लेन में रुकावट"],
  C059: ["पेन्शन थांबली", "पेंशन रुकी"],
  C060: ["सूडाच्या कारवाईची गोपनीय तक्रार", "बदले की कार्रवाई की गोपनीय शिकायत"],
};

const DEPARTMENT: Record<string, [string, string]> = {
  D001: ["सार्वजनिक बांधकाम विभाग", "लोक निर्माण विभाग"],
  D002: ["पाणीपुरवठा विभाग", "जल आपूर्ति विभाग"],
  D003: ["स्वच्छता विभाग", "स्वच्छता विभाग"],
  D004: ["सार्वजनिक आरोग्य विभाग", "सार्वजनिक स्वास्थ्य विभाग"],
  D005: ["वीज वितरण विभाग", "बिजली वितरण विभाग"],
  D006: ["महसूल विभाग", "राजस्व विभाग"],
  D007: ["ग्रामविकास विभाग", "ग्रामीण विकास विभाग"],
  D008: ["नगरपालिका प्रशासन", "नगरपालिका प्रशासन"],
  D009: ["महिला व बालविकास विभाग", "महिला एवं बाल विकास विभाग"],
  D010: ["सामाजिक न्याय विभाग", "सामाजिक न्याय विभाग"],
  D011: ["शिक्षण विभाग", "शिक्षा विभाग"],
  D012: ["परिवहन विभाग", "परिवहन विभाग"],
  D013: ["कृषी विभाग", "कृषि विभाग"],
  D014: ["पशुसंवर्धन विभाग", "पशुपालन विभाग"],
  D015: ["अन्न व नागरी पुरवठा विभाग", "खाद्य एवं नागरिक आपूर्ति विभाग"],
  D016: ["पोलीस / सार्वजनिक सुरक्षा", "पुलिस / सार्वजनिक सुरक्षा"],
  D017: ["जिल्हा महिला सहाय्य कक्ष", "ज़िला महिला सहायता कक्ष"],
  D018: ["जिल्हा बाल संरक्षण कक्ष", "ज़िला बाल संरक्षण इकाई"],
  D019: ["आपत्ती व्यवस्थापन कक्ष", "आपदा प्रबंधन कक्ष"],
  D020: ["जिल्हा तक्रार समन्वय कक्ष", "ज़िला शिकायत समन्वय कक्ष"],
  D021: ["रस्ते तपासणी कक्ष", "सड़क निरीक्षण प्रकोष्ठ"],
  D022: ["पाणीपुरवठा संचालन कक्ष", "जल संचालन प्रकोष्ठ"],
  D023: ["गटार देखभाल कक्ष", "सीवर रखरखाव प्रकोष्ठ"],
  D024: ["नागरी वनीकरण कक्ष", "शहरी वानिकी प्रकोष्ठ"],
  D025: ["सुगम्यता कक्ष", "सुगम्यता प्रकोष्ठ"],
  D026: ["आरोग्य तपासणी कक्ष", "स्वास्थ्य निरीक्षण प्रकोष्ठ"],
  D027: ["डिजिटल सेवा कक्ष", "डिजिटल सेवा प्रकोष्ठ"],
  D028: ["वाहतूक अभियांत्रिकी कक्ष", "यातायात अभियांत्रिकी प्रकोष्ठ"],
};

/** The district's places. They come from the server, so one settings file changes them everywhere. */
export interface District {
  name: Record<AppLanguage, string>;
  talukas: { name: string; local_name: string; lat: number; lng: number }[];
}

let district: District | null = null;
export const setDistrict = (value: District) => {
  district = value;
};
export const districtName = (language: AppLanguage) =>
  !district ? "" : language === "en" ? `${district.name.en} district` : district.name[language];
export const talukaNames = () => district?.talukas.map((t) => t.name) ?? [];

function pick(pair: [string, string] | undefined, language: AppLanguage, english: string): string {
  if (language === "en" || !pair) return english;
  return language === "mr" ? pair[0] : pair[1];
}

export const categoryName = (id: string, language: AppLanguage, english?: string) =>
  pick(CATEGORY[id], language, english || id);
export const departmentName = (id: string, language: AppLanguage, english?: string) =>
  pick(DEPARTMENT[id], language, english || id);
export const talukaName = (name: string, language: AppLanguage) =>
  language === "en" ? name : district?.talukas.find((t) => t.name === name)?.local_name || name;

/** With the same digits as on the stone, in every language. */
export function formatDate(value: string, language: AppLanguage): string {
  return new Date(value).toLocaleDateString(`${language}-IN-u-nu-latn`, { day: "numeric", month: "long" });
}

/** For a deadline of hours: the day and the time. */
export function formatHour(value: string, language: AppLanguage): string {
  return `${formatDate(value, language)}, ${new Date(value).toLocaleTimeString(`${language}-IN-u-nu-latn`, { hour: "numeric", minute: "2-digit" })}`;
}

/** Whole days on the calendar: 0 is today, below 0 is late. */
export function daysUntil(value: string): number {
  return Math.round((new Date(value).setHours(0, 0, 0, 0) - new Date().setHours(0, 0, 0, 0)) / 86_400_000);
}

export function fill(template: string, values: Record<string, string | number>): string {
  return template.replace(/\{(\w+)\}/g, (_, key: string) => String(values[key] ?? ""));
}

export type Stage = "received" | "working" | "fixed" | "closed" | "reopened";

export function stageOf(status: string): Stage {
  if (status === "Closed") return "closed";
  if (status === "Resolved" || status === "Auto-Resolved") return "fixed";
  if (status === "Disputed") return "reopened";
  if (status === "In Progress") return "working";
  return "received";
}

export function stageText(stage: Stage, t: Strings, answered = false): { label: string; sentence: string } {
  if (answered && stage === "fixed") return { label: t.stAnswered, sentence: t.sayAnswered };
  if (answered && stage === "closed") return { label: t.stClosed, sentence: t.sayAccepted };
  switch (stage) {
    case "closed":
      return { label: t.stClosed, sentence: t.sayClosed };
    case "fixed":
      return { label: t.stFixed, sentence: t.sayFixed };
    case "reopened":
      return { label: t.stReopened, sentence: t.sayReopened };
    case "working":
      return { label: t.stWorking, sentence: t.sayWorking };
    default:
      return { label: t.stReceived, sentence: t.sayReceived };
  }
}

/** Known problems have a sentence in every language. Other server messages exist only in English. */
export function errorText(err: unknown, language: AppLanguage): string {
  const t = TRANSLATIONS[language];
  if (!(err instanceof ApiError)) return t.errGeneric;
  const known: Partial<Record<ErrorKind, string>> = {
    offline: t.errOffline,
    session: t.errSession,
    wrongCode: t.errCode,
    badPhone: t.errPhone,
    tooMany: t.errTooMany,
    badPhoto: t.errPhoto,
    changed: t.errChanged,
  };
  return known[err.kind] ?? (language === "en" && err.message && err.message.length < 200 ? err.message : t.errGeneric);
}

export function deviceLanguage(): AppLanguage {
  const locale = Intl.DateTimeFormat().resolvedOptions().locale.toLowerCase();
  return locale.startsWith("mr") ? "mr" : locale.startsWith("hi") ? "hi" : "en";
}
