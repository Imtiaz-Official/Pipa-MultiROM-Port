package com.pipa.dolby;

import android.service.quicksettings.Tile;
import android.service.quicksettings.TileService;

/**
 * Quick Settings tile for toggling Dolby Atmos and viewing the active profile.
 */
public final class DolbyTileService extends TileService {

    @Override
    public void onStartListening() {
        super.onStartListening();
        DolbyService.syncWithState(this);
        syncTileState();
    }

    @Override
    public void onClick() {
        super.onClick();
        DolbyEngine engine = DolbyEngine.get();
        boolean currentlyOn = engine.ensureConnected()
                ? engine.getDsEnabled()
                : DolbyEngine.isSavedEnabled(this);
        boolean next = !currentlyOn;
        DolbyEngine.get().setEnabledAndRestore(this, next);
        DolbyService.syncWithState(this);
        syncTileState();
    }

    private void syncTileState() {
        Tile tile = getQsTile();
        if (tile == null) {
            return;
        }
        DolbyEngine engine = DolbyEngine.get();
        boolean connected = engine.ensureConnected();
        boolean on = connected ? engine.getDsEnabled() : DolbyEngine.isSavedEnabled(this);
        int prof = connected ? engine.getProfile() : DolbyEngine.getProfile(this);
        tile.setLabel("Dolby Atmos");
        tile.setSubtitle(on ? DolbyEngine.profileName(prof) : "Off");
        tile.setState(on ? Tile.STATE_ACTIVE : Tile.STATE_INACTIVE);
        tile.updateTile();
    }
}
