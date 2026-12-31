/** Where the front page sends the person after the sign-in. Read once, by the first screen behind it. */
let toList = false;

export const wantList = (yes: boolean) => {
  toList = yes;
};
export const takeWantList = () => {
  const now = toList;
  toList = false;
  return now;
};
