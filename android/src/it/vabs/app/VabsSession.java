package it.vabs.app;

import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import android.service.voice.VoiceInteractionSession;

/** Il tasto/gesto assistente apre V.A.B.S già in ascolto (?voce=1). Nessun dato letto dallo schermo. */
class VabsSession extends VoiceInteractionSession {
    VabsSession(Context c) {
        super(c);
    }

    @Override
    public void onShow(Bundle args, int showFlags) {
        super.onShow(args, showFlags);
        Intent i = new Intent(getContext(), MainActivity.class).putExtra(MainActivity.EXTRA_VOCE, true)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        startAssistantActivity(i);
        hide();
    }

    @Override
    public void onHandleAssist(AssistState state) {
        // volutamente vuoto: V.A.B.S non legge il contenuto dello schermo
    }
}
