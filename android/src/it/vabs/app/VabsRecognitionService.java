package it.vabs.app;

import android.content.Intent;
import android.os.Bundle;
import android.speech.RecognitionService;
import android.speech.SpeechRecognizer;

/** Riconoscitore «vuoto»: Android vuole che un assistente ne dichiari uno. NON ascolta e non registra nulla:
 *  ogni richiesta termina subito con un errore (la voce vera la fa MainActivity col riconoscimento di sistema). */
public class VabsRecognitionService extends RecognitionService {
    @Override protected void onStartListening(Intent intent, Callback cb) {
        try { cb.error(SpeechRecognizer.ERROR_CLIENT); } catch (Exception ignored) { }
    }
    @Override protected void onCancel(Callback cb) { }
    @Override protected void onStopListening(Callback cb) { }
}
