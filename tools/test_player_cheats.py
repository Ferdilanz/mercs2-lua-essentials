#!/usr/bin/env python3
"""tools/test_player_cheats.py -- offline behavioral tests for the cheat functions in src/10_player.lua and
src/14_human.lua (fuel and cash, infinite cash / fuel / ammo, and the weapon drops).

Same approach as tools/test_spawn.py: run the real framework Lua under lupa with the engine touchpoints
stubbed. MrxPmc.AddFuelQty and MrxPmc.AddCashQty below are ports of the game's own (resident/mrxpmc.lua,
AddCashQty and AddFuelQty), down to the clamps and the "CashAdded" post, so these tests check what the game
would do -- the fuel the tank ends up holding and the amount the HUD and stats are told about -- rather than
what the Ess code happens to pass along.

WHAT THIS PROVES: fillFuel tops up by the difference and resetFuel empties the tank, each reporting that
amount; both refuse cleanly with no player; infinite cash refunds every deduction and infinite fuel every
support's fuel, and both stop when turned off; the setters toggle when given no value, and the getters
follow them; dropAllWeapons drops each weapon once, and the primary and secondary drops stop when none is
left.

WHAT IT DOES NOT PROVE: that the game posts "SupportUsed" for every way fuel is spent, or that
Object.SetInfiniteAmmo holds across a level load. Those are engine facts and need a running game.

Usage: python tools/test_player_cheats.py   (exit 1 on any failure)
"""
import pathlib
import sys

try:
    from lupa import LuaRuntime
except ImportError:
    print("[test_player_cheats] needs lupa: pip install lupa")
    sys.exit(2)

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "src"

PRELUDE = r'''
-- 10_player.lua imports MrxPmc and MrxUtil; the game's import() binds a module, which here is a global
-- defined below.
import = function() end
_G.Ess = {}
Ess.Safe = {
  quiet = function(fn, ...) local ok,a,b,c,d,e,f = pcall(fn, ...) if not ok then return false end return true,a,b,c,d,e,f end,
  reject = function() return nil end,
}
Ess.Log = function() end

-- Script events: Ess.On.script registers a handler and hands back its stop(); POST runs every handler of a
-- name, as the game's Event.Post does for a persistent ScriptEvent.
HANDLERS = {}
function POST(sName, tPayload)
  for _, fn in pairs(HANDLERS[sName] or {}) do fn(tPayload) end
end
Ess.On = {
  script = function(sName, fn)
    HANDLERS[sName] = HANDLERS[sName] or {}
    local key = {}
    HANDLERS[sName][key] = fn
    return function() HANDLERS[sName][key] = nil end
  end,
}

-- The player's resources. NO_PLAYER makes the getters fail, as they do before a player exists.
FUEL, CAP, CASH, NO_PLAYER = 300, 1000, 5000, false
Player = {
  GetFuel = function() assert(not NO_PLAYER, "no player") return FUEL end,
  GetFuelCapacity = function() assert(not NO_PLAYER, "no player") return CAP end,
  AddFuel = function(n) FUEL = FUEL + n end,
  SetFuel = function(n) FUEL = n end,
  GetCash = function() return CASH end,
  SetCash = function(n) CASH = n end,
}

-- MrxPmc, ported from the game (resident/mrxpmc.lua). SHOWN records the amount each change tells the HUD
-- (DisplayResources / DisplayCash) and the stats, which is what a caller's arithmetic decides.
SHOWN = {}
MrxPmc = {}
function MrxPmc.AddFuelQty(nAmt)
  assert(not NO_PLAYER, "no player")
  local nNewAmt = FUEL + nAmt
  if nNewAmt <= CAP and 0 <= nNewAmt then
    Player.AddFuel(nAmt)
  elseif nNewAmt > CAP then
    Player.SetFuel(CAP)
  elseif nNewAmt < 0 then
    Player.SetFuel(0)
  end
  SHOWN[#SHOWN + 1] = { "fuel", nAmt }
end
function MrxPmc.AddCashQty(nAmt, bMateriel, sReason, bSuppressDisplay)
  local knBillion = 1000000000
  if knBillion < math.abs(nAmt) then
    if 0 < nAmt then nAmt = knBillion elseif nAmt < 0 then nAmt = -knBillion end
  end
  local nTotal = CASH + nAmt
  if knBillion < nTotal then nTotal = knBillion elseif nTotal < 0 then nTotal = 0 end
  Player.SetCash(nTotal)
  SHOWN[#SHOWN + 1] = { "cash", nAmt }
  POST("CashAdded", { nAmtAdded = nAmt })
end
function MrxPmc.SetFuelCapacity(n, bCheat, bDoNotSyncFuel)
  if bCheat or (n >= 300 and n <= 9999) then CAP = n return true end
  return false
end
function MrxPmc.AddFuelCapacity(n) CAP = CAP + n end
function MrxPmc.DisplayResources() end

-- Infinite ammo and the inventory.
AMMO = {}
Object = { SetInfiniteAmmo = function(uChar, bOn) AMMO[uChar] = bOn end }
INVENTORY = {}
Human = { Inventory = {
  GetAllWeapons = function(uChar) local t = {} for i, w in ipairs(INVENTORY) do t[i] = w.guid end return t end,
  GetPrimaryWeapon = function(uChar) for _, w in ipairs(INVENTORY) do if w.slot == "primary" then return w.guid end end end,
  GetSecondaryWeapon = function(uChar) for _, w in ipairs(INVENTORY) do if w.slot == "secondary" then return w.guid end end end,
  DropWeapon = function(uChar, uWeapon)
    for i, w in ipairs(INVENTORY) do if w.guid == uWeapon then table.remove(INVENTORY, i) DROPPED[#DROPPED + 1] = uWeapon return end end
    error("not held")
  end,
} }
'''

TESTS = r'''
local function eq(a, b, m) assert(a == b, (m or "") .. " -- got " .. tostring(a) .. ", wanted " .. tostring(b)) end
local function reset(fuel, cap, cash)
  FUEL, CAP, CASH, NO_PLAYER = fuel or 300, cap or 1000, cash or 5000, false
  SHOWN, DROPPED = {}, {}
end

-- ---- fillFuel: tops up by the difference --------------------------------------------------------------
reset(300, 1000)
eq(Ess.Player.fillFuel(0), true, "fillFuel succeeds")
eq(FUEL, 1000, "the tank is full")
eq(#SHOWN, 1, "one fuel change")
eq(SHOWN[1][2], 700, "and it reports the 700 added, not the 1000 capacity")

reset(1000, 1000)
eq(Ess.Player.fillFuel(0), true, "fillFuel on a full tank succeeds")
eq(FUEL, 1000, "and leaves it full")
eq(SHOWN[1][2], 0, "adding nothing")

reset() NO_PLAYER = true
eq(Ess.Player.fillFuel(0), false, "with no player fillFuel refuses rather than erroring")
eq(#SHOWN, 0, "and changes nothing")

-- ---- resetFuel: empties the tank ----------------------------------------------------------------------
reset(300, 1000)
eq(Ess.Player.resetFuel(0), true, "resetFuel succeeds")
eq(FUEL, 0, "the tank is empty")
eq(SHOWN[1][2], -300, "and it reports the 300 taken away")

reset(0, 1000)
eq(Ess.Player.resetFuel(0), true, "resetFuel on an empty tank succeeds")
eq(FUEL, 0, "and leaves it empty")

reset() NO_PLAYER = true
eq(Ess.Player.resetFuel(0), false, "with no player resetFuel refuses rather than erroring")

-- ---- fuel capacity ------------------------------------------------------------------------------------
reset(300, 1000)
eq(Ess.Player.setFuelCapacity(20000), true, "setFuelCapacity goes past the normal maximum")
eq(CAP, 20000, "to the value asked for")
reset(300, 1000)
eq(Ess.Player.addFuelCapacity(500), true, "addFuelCapacity succeeds")
eq(CAP, 1500, "adding to the capacity")

-- ---- infinite cash ------------------------------------------------------------------------------------
reset(300, 1000, 5000)
eq(Ess.Player.getInfiniteCash(0), false, "infinite cash starts off")
eq(Ess.Player.setInfiniteCash(0, true), true, "turning it on")
eq(Ess.Player.getInfiniteCash(0), true, "the getter follows")
MrxPmc.AddCashQty(-1200)
eq(CASH, 5000, "a deduction is refunded")
MrxPmc.AddCashQty(300)
eq(CASH, 5300, "income still counts")
eq(Ess.Player.setInfiniteCash(0, true), true, "turning it on again is harmless")
MrxPmc.AddCashQty(-100)
eq(CASH, 5300, "and refunds once, not twice")
eq(Ess.Player.setInfiniteCash(0), false, "no value toggles it off")
MrxPmc.AddCashQty(-1000)
eq(CASH, 4300, "with it off, a deduction sticks")
eq(Ess.Player.getInfiniteCash(0), false, "and the getter follows")

-- ---- infinite fuel ------------------------------------------------------------------------------------
reset(500, 1000)
eq(Ess.Player.setInfiniteFuel(0, true), true, "infinite fuel on")
eq(Ess.Player.getInfiniteFuel(0), true, "the getter follows")
-- a support call as the game makes one (resident/mrxsupport.lua, BeginSupportSequence): take the fuel,
-- then post "SupportUsed" with what was taken
MrxPmc.AddFuelQty(-200)
POST("SupportUsed", { nFuelConsumed = 200 })
eq(FUEL, 500, "the support's fuel is refunded")
POST("SupportUsed", { nFuelConsumed = nil })
eq(FUEL, 500, "a support that cost no fuel refunds nothing")
eq(Ess.Player.setInfiniteFuel(0, false), false, "infinite fuel off")
MrxPmc.AddFuelQty(-200)
POST("SupportUsed", { nFuelConsumed = 200 })
eq(FUEL, 300, "with it off, the fuel stays spent")

-- ---- infinite ammo ------------------------------------------------------------------------------------
eq(Ess.Human.getInfiniteAmmo(7), false, "infinite ammo starts off")
eq(Ess.Human.setInfiniteAmmo(7, true), true, "on")
eq(AMMO[7], true, "through Object.SetInfiniteAmmo")
eq(Ess.Human.getInfiniteAmmo(7), true, "the getter follows")
eq(Ess.Human.setInfiniteAmmo(7), false, "no value toggles it off")
eq(AMMO[7], false, "in the engine too")
eq(Ess.Human.setInfiniteAmmo(7, false), false, "an explicit false stays off")

-- ---- weapon drops -------------------------------------------------------------------------------------
local function arm() INVENTORY = {
  { guid = 11, slot = "primary" }, { guid = 12, slot = "primary" },
  { guid = 21, slot = "secondary" }, { guid = 22, slot = "secondary" },
} end

reset() arm()
eq(Ess.Human.dropAllWeapons(7), 4, "dropAllWeapons drops all four")
eq(#INVENTORY, 0, "leaving nothing held")
eq(#DROPPED, 4, "each dropped once")
eq(Ess.Human.dropAllWeapons(nil), 0, "no character drops nothing")

reset() arm()
eq(Ess.Human.dropAllPrimaryWeapons(7), 2, "dropAllPrimaryWeapons drops both primaries")
eq(#INVENTORY, 2, "and only those")
eq(Ess.Human.dropAllSecondaryWeapons(7, 1), 1, "a count of 1 drops one secondary")
eq(Ess.Human.dropAllSecondaryWeapons(7), 1, "then the default count drops the other and stops")
eq(#INVENTORY, 0, "leaving nothing held")
eq(Ess.Human.dropAllPrimaryWeapons(7, 0), 0, "a count below 1 drops nothing")
return true
'''


def main():
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute(PRELUDE)
    for f in ("22_state.lua", "10_player.lua", "14_human.lua"):
        # each src file is wrapped exactly as build/merge.py wraps it, so a top-level local can't leak
        lua.execute("do\n" + (SRC / f).read_text(encoding="utf-8") + "\nend")
    try:
        lua.execute(TESTS)
    except Exception as e:
        print("[FAIL] " + str(e))
        return 1
    print("[test_player_cheats] all fuel, cash, ammo and weapon-drop checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
