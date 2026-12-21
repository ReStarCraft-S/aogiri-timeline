// Firebaseの設定（Googleログイン用）。まだ設定していないときは null のままでOK（印と再生リストは端末だけに保存されます）。
// Firebaseのコンソールで表示される firebaseConfig の中身をここに貼ります。
// ※この値はページを開く人のブラウザに必ず届く「公開用の識別子」で、パスワードではありません。
window.FIREBASE_CONFIG = {
  apiKey: "AIzaSyAjfKuCGF7exhw6DJWfus8U2uiuGYOx6pg",
  authDomain: "aogiri-timeline.firebaseapp.com",
  projectId: "aogiri-timeline",
  storageBucket: "aogiri-timeline.firebasestorage.app",
  messagingSenderId: "330524671212",
  appId: "1:330524671212:web:5b1ccd10af3a00c371b9c9"
};;
// 出演者の手直しができる人（スタさん）のユーザーID。ログイン後に分かるので、あとで入れます。
window.FIREBASE_OWNER_UID = "1xdCwbKxUOSs2aPr8m7RCBDijoV2";
