# Bharat AI CRM · Build with Gemini

A voice-first khata for an Indian kirana shop. The working prototype uses Gemini Live to interpret Hindi, Hinglish, and English. The backend looks up customers, prices and balances in PostgreSQL rather than asking the model to invent them.

[Try the reviewer demo](https://merchant-ai-review-53ypqiuhna-uc.a.run.app)

Choose **Kirana**. Try “Rahul Sharma… nahi, Rahul Verma ka payment reminder banao.” The app shows the verified balance and an unsent draft. You can also build or correct a multi-item bill, record a credit sale or a cash payment, print a saved receipt, and reconcile the khata.

The reviewer instance uses a separate sample database. Real reminder email is disabled there. Please use the example names and do not enter real customer or payment details.

The app uses React, TypeScript, FastAPI, PostgreSQL, and Gemini Live on Google Cloud. See [setup and deployment](merchant-ai/README.md), [demo steps](merchant-ai/DEMO.md), and [test cases](merchant-ai/TEST-CASES.md). This repo is separate from the original Scaler submission.
