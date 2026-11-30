# Rapport de génération de la netlist

- Composants : **590** (BT 1, C 170, D 95, F 16, FB 3, J 31, JP 2, K 18, L 4, Q 9, R 195, SW 1, TP 14, U 28, X 3)
- Broches : **2173** dont 2072 connectées et 101 déclarées non connectées
- Équipotentielles : **468**
- Contrôles : noms de broches vérifiés, aucune broche oubliée, aucune double affectation

## Équipotentielles à une seule broche

Normal pour les points de test ; à examiner sinon.


## Sources des brochages

- **24AA025E-OT** : KiCad kicad-symbols
- **74AHCT125** : KiCad kicad-symbols (hérite de 74LS125)
- **A7670E** : github.com/Keith-Brian/kicad-custom-libraries, recoupé avec yyewolf/lte-gateway
- **BAT54C** : KiCad kicad-symbols (anode/cathode déduites du dessin)
- **BAV99** : KiCad kicad-symbols (anode/cathode déduites du dessin)
- **CD74HC4067M** : KiCad kicad-symbols
- **ESDA6V1-5SC6** : KiCad kicad-symbols
- **FDS9435A** : KiCad kicad-symbols (hérite de IRF7404)
- **G5LE-1** : KiCad kicad-symbols (noms déduits du dessin : lame au repos sur NC)
- **G5V-1** : KiCad kicad-symbols (noms déduits du dessin : lame au repos sur NC)
- **HR911105A** : KiCad kicad-symbols
- **INA226** : KiCad kicad-symbols
- **IRF7403** : KiCad kicad-symbols (hérite de IRF8721PBF-1)
- **IS42S32800J-6TL** : github.com/rohamid/chroma-pixel-h743, recoupé avec UzixLS/kicad-libs-my (IS42S32800D-6TL)
- **LAN8742A** : KiCad kicad-symbols
- **LM5176PWP** : KiCad kicad-symbols (LM5176PWP hérite de LM5175PWP)
- **LM74700** : KiCad kicad-symbols
- **LMR33630ADDA** : KiCad kicad-symbols (LMR33630ADDA hérite de LMR33640ADDA)
- **MAX98357A** : KiCad kicad-symbols
- **MICROSD_DM3AT** : KiCad kicad-symbols (Micro_SD_Card_Det_Hirose_DM3AT / Det2) ; blindage renuméroté SH -> 11 comme l'empreinte DM3AT
- **MMBT3904** : KiCad kicad-symbols (hérite de Q_NPN_BEC)
- **SIM_CARD** : KiCad kicad-symbols (SIM_Card, compatible empreinte micro-SIM JAE SF53S006)
- **SN75LVDS83B** : github.com/exentio/koyomi-lvds-hat
- **STM32H743BITx** : KiCad kicad-symbols
- **SWD_10** : KiCad kicad-symbols
- **TLV75533PDBV** : KiCad kicad-symbols (hérite de TLV70012_SOT23-5)
- **TPD4E05U06DQA** : KiCad kicad-symbols (hérite de TPD4EUSB30)
- **TPIC6B595** : github.com/Digi-Key/digikey-kicad-library (dk_Logic-Shift-Registers)
- **TPL5010** : KiCad kicad-symbols (Timer/TPL5010) ; fonctionnement d'après la datasheet TI SNAS651A
- **TPS22918DBV** : github.com/mibs510/OpenXTCM5-Head-Unit, recoupé avec yyewolf/lte-gateway
- **TPS3823-33DBV** : KiCad kicad-symbols
- **TPS62130** : KiCad kicad-symbols
- **TXS0108EPW** : KiCad kicad-symbols
- **USBLC6-2SC6** : KiCad kicad-symbols (hérite de USBLC6-2P6)
- **USB_C_16P** : KiCad kicad-symbols ; blindage renuméroté SH -> S1 comme l'empreinte HRO TYPE-C-31-M-12
- **W25Q128JVS** : KiCad kicad-symbols (hérite de W25Q32JVSS)
