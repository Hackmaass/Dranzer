import { ApiError, type ErrorKind } from "../api/client";

export type AppLanguage = "en" | "mr" | "hi";

const en = {
  tagline: "Tell the district about a problem near you, and follow it until it is fixed.",
  signInTitle: "Report a local problem",
  mobile: "Mobile number",
  name: "Your name (optional)",
  sendCode: "Send code",
  codeSent: "Enter the code sent to",
  code: "Code",
  signIn: "Sign in",
  changeNumber: "Change number",
  resend: "Send again",
  anonymous: "Continue without a number",
  anonymousNote: "Your name and number are not asked. You can follow the complaint only until you log out.",
  wait: "Please wait…",
  offlineBanner: "The service cannot be reached right now.",
  serverAddress: "Server address",
  logOut: "Log out",
  language: "Language",

  newTab: "New complaint",
  listTab: "My complaints",
  step: "Step {n} of 3",
  back: "Back",
  next: "Next",

  tellTitle: "What is the problem?",
  tellHint: "Speak or type in Marathi, Hindi or English.",
  tellPlaceholder: "Example: The water pipe near the school has been leaking for three days.",
  orType: "Or type it here",
  record: "Record your voice",
  stop: "Stop recording",
  recording: "Recording",
  recorded: "Recording ready",
  play: "Play",
  stopPlay: "Stop",
  deleteItem: "Delete",
  deleted: "Deleted.",
  undo: "Undo",
  micDenied: "The microphone is not allowed. Turn it on in settings, or type your complaint.",
  micFailed: "Recording did not work. Please type your complaint.",
  needWords: "Record your voice or type a few words first.",
  hideMe: "Hide my identity",
  hideMeNote: "Officers will not see your name, number or exact place.",
  hiddenAlready: "You are using the app without a number, so your identity is hidden.",

  whereTitle: "Where is it?",
  taluka: "Taluka",
  chooseTaluka: "Choose your taluka",
  locality: "Village, area or landmark",
  localityPlaceholder: "Example: near CIDCO bus stand",
  useLocation: "Add my current location",
  locationAdded: "Location added",
  locationDenied: "Location is not allowed. The taluka and area are enough.",
  photoTitle: "Photo (optional)",
  takePhoto: "Take a photo",
  choosePhoto: "Choose a photo",
  photoDenied: "Photos are not allowed. You can continue without one.",
  photoPrivacy: "Location details inside the photo are removed.",
  needPlace: "Choose a taluka and write the area.",
  prepare: "Check my complaint",
  preparing: "Reading your complaint…",

  answerTitle: "The answer",
  stAnswered: "Answered, please check",
  sayAnswered: "Does this answer your question?",
  sayAccepted: "You accepted the answer.",
  yesAnswered: "Yes, this answers it",
  notAnswered: "No, I need a person",
  oneQuestion: "One question",
  skip: "Skip",

  checkTitle: "Is this right?",
  checkHint: "Nothing is sent until you press Send.",
  yourWords: "Your complaint",
  problemType: "Type of problem",
  notHeard: "The recording could not be turned into text. Please write a few words here.",
  unsureType: "An officer will choose",
  change: "Change",
  goesTo: "Will go to",
  place: "Place",
  photoAdded: "Photo added",
  addMore: "Adding this will help:",
  personReviews: "An officer will read this complaint personally.",
  danger: "If someone is in danger now, call 112.",
  call112: "Call 112",
  tooShort: "Write a little more about the problem.",
  send: "Send complaint",
  sending: "Sending…",
  listen: "Listen",
  loadingVoice: "Preparing…",
  noVoice: "Voice is not available on this phone.",

  sentTitle: "Complaint sent",
  sentNumber: "Complaint number",
  sentNext: "{dept} will look at it. The target is {date}.",
  sentReview: "An officer will check it first.",
  typeChanged: "The type was changed to “{type}” after checking.",
  viewComplaint: "See its progress",
  another: "Report another problem",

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
  photoLoading: "Loading photo…",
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
  howDecided: "How the AI read this complaint",

  errOffline: "No connection. Check your internet and try again.",
  errGeneric: "Something went wrong. Please try again.",
  errSession: "Please sign in again.",
  errCode: "That code is wrong or has expired. Check it, or ask for a new one.",
  errPhone: "Check the mobile number. It should have 10 digits.",
  errTooMany: "Too many tries. Please wait a few minutes and try again.",
  errPhoto: "This photo cannot be used. Choose a JPG, PNG or WebP photo smaller than 10 MB, or remove it.",
  errChanged: "This complaint has just changed. Go back and open it again.",
};

export type Strings = typeof en;

const mr: Strings = {
  tagline: "तुमच्या जवळची समस्या जिल्हा प्रशासनाला सांगा आणि ती सुटेपर्यंत माहिती मिळवा.",
  signInTitle: "स्थानिक समस्या नोंदवा",
  mobile: "मोबाईल नंबर",
  name: "तुमचे नाव (ऐच्छिक)",
  sendCode: "कोड पाठवा",
  codeSent: "या नंबरवर पाठवलेला कोड लिहा:",
  code: "कोड",
  signIn: "पुढे जा",
  changeNumber: "नंबर बदला",
  resend: "पुन्हा पाठवा",
  anonymous: "नंबर न देता पुढे जा",
  anonymousNote: "तुमचे नाव किंवा नंबर विचारला जात नाही. लॉग आउट करेपर्यंतच तुम्ही तक्रार पाहू शकता.",
  wait: "कृपया थांबा…",
  offlineBanner: "सध्या सेवेशी संपर्क होत नाही.",
  serverAddress: "सर्व्हरचा पत्ता",
  logOut: "लॉग आउट",
  language: "भाषा",

  newTab: "नवीन तक्रार",
  listTab: "माझ्या तक्रारी",
  step: "पायरी {n} / 3",
  back: "मागे",
  next: "पुढे",

  tellTitle: "काय समस्या आहे?",
  tellHint: "मराठी, हिंदी किंवा इंग्रजीत बोला किंवा लिहा.",
  tellPlaceholder: "उदा. शाळेजवळची पाण्याची पाईप तीन दिवसांपासून गळत आहे.",
  orType: "किंवा येथे लिहा",
  record: "बोलून सांगा",
  stop: "रेकॉर्डिंग थांबवा",
  recording: "रेकॉर्डिंग सुरू आहे",
  recorded: "रेकॉर्डिंग तयार आहे",
  play: "ऐका",
  stopPlay: "थांबवा",
  deleteItem: "काढून टाका",
  deleted: "काढून टाकले.",
  undo: "परत आणा",
  micDenied: "मायक्रोफोनची परवानगी नाही. सेटिंगमध्ये परवानगी द्या किंवा तक्रार लिहा.",
  micFailed: "रेकॉर्डिंग झाले नाही. कृपया तक्रार लिहा.",
  needWords: "आधी बोला किंवा काही शब्द लिहा.",
  hideMe: "माझी ओळख लपवा",
  hideMeNote: "अधिकाऱ्यांना तुमचे नाव, नंबर किंवा नेमके ठिकाण दिसणार नाही.",
  hiddenAlready: "तुम्ही नंबर न देता ॲप वापरत आहात, म्हणून तुमची ओळख लपलेली आहे.",

  whereTitle: "समस्या कुठे आहे?",
  taluka: "तालुका",
  chooseTaluka: "तुमचा तालुका निवडा",
  locality: "गाव, परिसर किंवा जवळची खूण",
  localityPlaceholder: "उदा. सिडको बस स्थानकाजवळ",
  useLocation: "माझे सध्याचे ठिकाण जोडा",
  locationAdded: "ठिकाण जोडले",
  locationDenied: "ठिकाणाची परवानगी नाही. तालुका आणि परिसर पुरेसा आहे.",
  photoTitle: "फोटो (ऐच्छिक)",
  takePhoto: "फोटो काढा",
  choosePhoto: "फोटो निवडा",
  photoDenied: "फोटोची परवानगी नाही. फोटोशिवाय पुढे जाऊ शकता.",
  photoPrivacy: "फोटोमधील ठिकाणाची माहिती काढून टाकली जाते.",
  needPlace: "तालुका निवडा आणि परिसर लिहा.",
  prepare: "माझी तक्रार तपासा",
  preparing: "तुमची तक्रार वाचत आहे…",

  answerTitle: "उत्तर",
  stAnswered: "उत्तर दिले, कृपया पाहा",
  sayAnswered: "यातून तुमच्या प्रश्नाचे उत्तर मिळाले का?",
  sayAccepted: "तुम्ही हे उत्तर स्वीकारले.",
  yesAnswered: "हो, उत्तर मिळाले",
  notAnswered: "नाही, अधिकाऱ्याशी बोलायचे आहे",
  oneQuestion: "एक प्रश्न",
  skip: "वगळा",

  checkTitle: "हे बरोबर आहे का?",
  checkHint: "तुम्ही ‘पाठवा’ दाबेपर्यंत काहीही पाठवले जात नाही.",
  yourWords: "तुमची तक्रार",
  problemType: "समस्येचा प्रकार",
  notHeard: "रेकॉर्डिंगमधील शब्द समजले नाहीत. कृपया येथे थोडक्यात लिहा.",
  unsureType: "अधिकारी ठरवतील",
  change: "बदला",
  goesTo: "कोणाकडे जाईल",
  place: "ठिकाण",
  photoAdded: "फोटो जोडला",
  addMore: "ही माहिती दिल्यास मदत होईल:",
  personReviews: "ही तक्रार अधिकारी स्वतः वाचतील.",
  danger: "कोणी आत्ता धोक्यात असेल तर 112 वर फोन करा.",
  call112: "112 वर फोन करा",
  tooShort: "समस्येबद्दल थोडे अधिक लिहा.",
  send: "तक्रार पाठवा",
  sending: "पाठवत आहे…",
  listen: "ऐका",
  loadingVoice: "तयार होत आहे…",
  noVoice: "या फोनवर आवाज उपलब्ध नाही.",

  sentTitle: "तक्रार पाठवली",
  sentNumber: "तक्रार क्रमांक",
  sentNext: "{dept} याकडे लक्ष देईल. अपेक्षित तारीख {date}.",
  sentReview: "आधी एक अधिकारी ती तपासतील.",
  typeChanged: "तपासणीनंतर प्रकार बदलून “{type}” केला आहे.",
  viewComplaint: "प्रगती पहा",
  another: "दुसरी समस्या नोंदवा",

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
  photoLoading: "फोटो येत आहे…",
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
  howDecided: "AI ने ही तक्रार कशी वाचली",

  errOffline: "इंटरनेट नाही. कनेक्शन तपासा आणि पुन्हा प्रयत्न करा.",
  errGeneric: "काहीतरी चुकले. कृपया पुन्हा प्रयत्न करा.",
  errSession: "कृपया पुन्हा साइन इन करा.",
  errCode: "कोड चुकीचा आहे किंवा त्याची मुदत संपली आहे. कोड तपासा किंवा नवीन कोड मागवा.",
  errPhone: "मोबाईल नंबर तपासा. तो 10 अंकी असावा.",
  errTooMany: "खूप वेळा प्रयत्न झाले. काही मिनिटे थांबून पुन्हा प्रयत्न करा.",
  errPhoto: "हा फोटो वापरता येत नाही. 10 MB पेक्षा लहान JPG, PNG किंवा WebP फोटो निवडा किंवा फोटो काढून टाका.",
  errChanged: "ही तक्रार नुकतीच बदलली आहे. मागे जाऊन ती पुन्हा उघडा.",
};

const hi: Strings = {
  tagline: "अपने आसपास की समस्या ज़िला प्रशासन को बताएं और हल होने तक जानकारी पाएं.",
  signInTitle: "स्थानीय समस्या दर्ज करें",
  mobile: "मोबाइल नंबर",
  name: "आपका नाम (वैकल्पिक)",
  sendCode: "कोड भेजें",
  codeSent: "इस नंबर पर भेजा गया कोड लिखें:",
  code: "कोड",
  signIn: "आगे बढ़ें",
  changeNumber: "नंबर बदलें",
  resend: "फिर से भेजें",
  anonymous: "नंबर दिए बिना आगे बढ़ें",
  anonymousNote: "आपका नाम या नंबर नहीं पूछा जाता. लॉग आउट करने तक ही आप शिकायत देख सकते हैं.",
  wait: "कृपया रुकें…",
  offlineBanner: "अभी सेवा से संपर्क नहीं हो रहा है.",
  serverAddress: "सर्वर का पता",
  logOut: "लॉग आउट",
  language: "भाषा",

  newTab: "नई शिकायत",
  listTab: "मेरी शिकायतें",
  step: "चरण {n} / 3",
  back: "पीछे",
  next: "आगे",

  tellTitle: "क्या समस्या है?",
  tellHint: "मराठी, हिंदी या अंग्रेज़ी में बोलें या लिखें.",
  tellPlaceholder: "जैसे: स्कूल के पास पानी का पाइप तीन दिन से लीक हो रहा है.",
  orType: "या यहां लिखें",
  record: "बोलकर बताएं",
  stop: "रिकॉर्डिंग रोकें",
  recording: "रिकॉर्डिंग चालू है",
  recorded: "रिकॉर्डिंग तैयार है",
  play: "सुनें",
  stopPlay: "रोकें",
  deleteItem: "हटाएं",
  deleted: "हटा दिया.",
  undo: "वापस लाएं",
  micDenied: "माइक्रोफ़ोन की अनुमति नहीं है. सेटिंग में अनुमति दें या शिकायत लिखें.",
  micFailed: "रिकॉर्डिंग नहीं हुई. कृपया शिकायत लिखें.",
  needWords: "पहले बोलें या कुछ शब्द लिखें.",
  hideMe: "मेरी पहचान छिपाएं",
  hideMeNote: "अधिकारियों को आपका नाम, नंबर या सही जगह नहीं दिखेगी.",
  hiddenAlready: "आप बिना नंबर के ऐप चला रहे हैं, इसलिए आपकी पहचान छिपी हुई है.",

  whereTitle: "समस्या कहां है?",
  taluka: "तालुका",
  chooseTaluka: "अपना तालुका चुनें",
  locality: "गांव, इलाका या पास की पहचान",
  localityPlaceholder: "जैसे: सिडको बस स्टैंड के पास",
  useLocation: "मेरी मौजूदा जगह जोड़ें",
  locationAdded: "जगह जोड़ी गई",
  locationDenied: "जगह की अनुमति नहीं है. तालुका और इलाका काफ़ी है.",
  photoTitle: "फ़ोटो (वैकल्पिक)",
  takePhoto: "फ़ोटो लें",
  choosePhoto: "फ़ोटो चुनें",
  photoDenied: "फ़ोटो की अनुमति नहीं है. आप बिना फ़ोटो के आगे बढ़ सकते हैं.",
  photoPrivacy: "फ़ोटो में छिपी जगह की जानकारी हटा दी जाती है.",
  needPlace: "तालुका चुनें और इलाका लिखें.",
  prepare: "मेरी शिकायत जांचें",
  preparing: "आपकी शिकायत पढ़ी जा रही है…",

  answerTitle: "जवाब",
  stAnswered: "जवाब दिया गया, कृपया देखें",
  sayAnswered: "क्या इससे आपके सवाल का जवाब मिला?",
  sayAccepted: "आपने यह जवाब स्वीकार किया।",
  yesAnswered: "हां, जवाब मिल गया",
  notAnswered: "नहीं, अधिकारी से बात करनी है",
  oneQuestion: "एक सवाल",
  skip: "छोड़ें",

  checkTitle: "क्या यह सही है?",
  checkHint: "जब तक आप ‘भेजें’ नहीं दबाते, कुछ नहीं भेजा जाता.",
  yourWords: "आपकी शिकायत",
  problemType: "समस्या का प्रकार",
  notHeard: "रिकॉर्डिंग के शब्द समझ नहीं आए. कृपया यहां थोड़ा लिखें.",
  unsureType: "अधिकारी तय करेंगे",
  change: "बदलें",
  goesTo: "किसके पास जाएगी",
  place: "जगह",
  photoAdded: "फ़ोटो जोड़ी गई",
  addMore: "यह जानकारी देने से मदद मिलेगी:",
  personReviews: "यह शिकायत अधिकारी खुद पढ़ेंगे.",
  danger: "अगर कोई अभी खतरे में है तो 112 पर फ़ोन करें.",
  call112: "112 पर फ़ोन करें",
  tooShort: "समस्या के बारे में थोड़ा और लिखें.",
  send: "शिकायत भेजें",
  sending: "भेजी जा रही है…",
  listen: "सुनें",
  loadingVoice: "तैयार हो रहा है…",
  noVoice: "इस फ़ोन पर आवाज़ उपलब्ध नहीं है.",

  sentTitle: "शिकायत भेज दी गई",
  sentNumber: "शिकायत नंबर",
  sentNext: "{dept} इस पर ध्यान देगा. अनुमानित तारीख {date}.",
  sentReview: "पहले एक अधिकारी इसकी जांच करेंगे.",
  typeChanged: "जांच के बाद प्रकार बदलकर “{type}” किया गया है.",
  viewComplaint: "प्रगति देखें",
  another: "दूसरी समस्या दर्ज करें",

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
  photoLoading: "फ़ोटो आ रही है…",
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
  howDecided: "AI ने यह शिकायत कैसे पढ़ी",

  errOffline: "इंटरनेट नहीं है. कनेक्शन जांचें और फिर कोशिश करें.",
  errGeneric: "कुछ गड़बड़ हुई. कृपया फिर कोशिश करें.",
  errSession: "कृपया फिर से साइन इन करें.",
  errCode: "कोड गलत है या उसका समय खत्म हो गया है. कोड जांचें या नया कोड मंगाएं.",
  errPhone: "मोबाइल नंबर जांचें. इसमें 10 अंक होने चाहिए.",
  errTooMany: "बहुत बार कोशिश हुई. कुछ मिनट रुककर फिर कोशिश करें.",
  errPhoto: "यह फ़ोटो इस्तेमाल नहीं हो सकती. 10 MB से छोटी JPG, PNG या WebP फ़ोटो चुनें या फ़ोटो हटाएं.",
  errChanged: "यह शिकायत अभी-अभी बदली है. पीछे जाकर इसे फिर से खोलें.",
};

export const TRANSLATIONS: Record<AppLanguage, Strings> = { en, mr, hi };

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

export function formatDate(value: string, language: AppLanguage): string {
  return new Date(value).toLocaleDateString(`${language}-IN`, { day: "numeric", month: "long" });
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
