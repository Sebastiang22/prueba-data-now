require('dotenv').config();
const { default: makeWASocket, DisconnectReason, useMultiFileAuthState } = require('@whiskeysockets/baileys');
const axios = require('axios');
const qrcode = require('qrcode-terminal');

let globalSocket = null;

// Array global para almacenar mensajes entrantes (opcional)
let newMessages = [];

/**
 * Extrae un texto utilizable desde una respuesta del webhook con formatos variables.
 *
 * @param {any} data - Cuerpo devuelto por el webhook
 * @returns {string|null} Texto plano si se encuentra, de lo contrario null
 */
function extractWebhookText(data) {
    // Respuesta vacía o nula
    if (data == null) return null;

    // Si es una cadena directa
    if (typeof data === 'string') {
        const trimmed = data.trim();
        return trimmed.length ? trimmed : null;
    }

    // Si trae content directo
    if (typeof data.content === 'string' && data.content.trim()) {
        return data.content.trim();
    }

    // Estilo OpenAI: choices[0].message.content | delta.content | text
    if (Array.isArray(data.choices) && data.choices.length > 0) {
        const choice = data.choices[0];
        const candidate = choice?.message?.content || choice?.delta?.content || choice?.text;
        if (typeof candidate === 'string' && candidate.trim()) {
            return candidate.trim();
        }
    }

    // Array de objetos con output/content/text
    if (Array.isArray(data)) {
        const parts = data
            .map((item) => {
                if (typeof item === 'string') return item;
                return item?.output || item?.content || item?.text || null;
            })
            .filter((v) => typeof v === 'string' && v.trim());
        if (parts.length) return parts.join('\n\n').trim();
    }

    // Objeto con output/text
    if (typeof data.output === 'string' && data.output.trim()) {
        return data.output.trim();
    }
    if (typeof data.text === 'string' && data.text.trim()) {
        return data.text.trim();
    }

    // Anidado en data.data
    if (data.data) {
        return extractWebhookText(data.data);
    }

    return null;
}

/**
 * Función para conectar a WhatsApp usando baileys
 */
async function connectToWhatsApp() {
    const { state, saveCreds } = await useMultiFileAuthState('auth_info_baileys');
    
    const sock = makeWASocket({
        auth: state,
        printQRInTerminal: true,
        connectTimeoutMs: 60000,
        maxRetries: 5,
        retryDelayMs: 1000
    });

    globalSocket = sock;

    // Manejo de actualización de conexión
    sock.ev.on('connection.update', (update) => {
        const { connection, lastDisconnect, qr } = update;
        console.log('📡 Estado de conexión WhatsApp:', update);

        if (qr) {
            console.log('🔄 Se generó un nuevo código QR');
            console.log('\n======== CÓDIGO QR PARA WHATSAPP ========');
            qrcode.generate(qr, { small: true });
            console.log('==========================================\n');
            console.log('📱 Escanea el código QR con tu teléfono para conectar WhatsApp');
        }

        if (connection === 'close') {
            const shouldReconnect = (lastDisconnect.error)?.output?.statusCode !== DisconnectReason.loggedOut;
            console.log('❌ Conexión cerrada:', lastDisconnect.error, 'Reconectando:', shouldReconnect);
            if (shouldReconnect) {
                connectToWhatsApp();
            }
        } else if (connection === 'open') {
            console.log('✅ Conexión WhatsApp establecida');
        }
    });

    // Guarda las credenciales cuando se actualicen
    sock.ev.on('creds.update', saveCreds);

    // Evento para recibir mensajes entrantes
    // Agregar al inicio del archivo, después de las importaciones
    const messageQueues = new Map();
    const DELAY_TIME = 0; // 5 segundos de espera
    
    // Modificar el evento de mensajes
    sock.ev.on('messages.upsert', async ({ messages, type }) => {
        console.log('📨 Mensaje recibido:', type, messages.length);
    
        for (const message of messages) {
            if (!message.message) continue;
            if (message.key.fromMe) continue;
    
            const remoteJid = message.key.remoteJid;
            const queryText = message.message.conversation || 
                             message.message.extendedTextMessage?.text || 
                             message.message.imageMessage?.caption ||
                             'Mensaje multimedia';
    
            // Verificar si el mensaje es una ubicación
            if (message.message.locationMessage) {
                const location = message.message.locationMessage;
                console.log('📍 Ubicación recibida:', {
                    latitude: location.degreesLatitude,
                    longitude: location.degreesLongitude,
                    name: location.name || 'Sin nombre',
                    address: location.address || 'Sin dirección'
                });
            }
    
            const newMessage = {
                from: remoteJid,
                sender: message.pushName || remoteJid.split('@')[0],
                message: queryText,
                timestamp: (message.messageTimestamp * 1000) || Date.now(),
                type: Object.keys(message.message)[0]
            };
    
            // Agregar mensaje a la cola del usuario
            if (!messageQueues.has(remoteJid)) {
                messageQueues.set(remoteJid, {
                    messages: [],
                    timeoutId: null
                });
            }
    
            const userQueue = messageQueues.get(remoteJid);
            userQueue.messages.push(newMessage);
    
            // Limpiar el timeout anterior si existe
            if (userQueue.timeoutId) {
                clearTimeout(userQueue.timeoutId);
            }
    
            // Establecer nuevo timeout
            userQueue.timeoutId = setTimeout(async () => {
                try {
                    const messages = userQueue.messages;
                    messageQueues.delete(remoteJid); // Limpiar la cola
    
                    // Combinar todos los mensajes
                    const combinedQuery = messages.map(m => m.message).join('\n');
                    
                    const payload = {
                        messages: [
                            {
                                role: "user",
                                content: combinedQuery
                            }
                        ]
                    };
    
                    const response = await axios.post('http://localhost:5678/webhook/agente-dataknow', payload, {
                        params: {
                            phone: remoteJid.split('@')[0]
                        }
                    });
                    console.log('✅ Respuesta de API agent/chat/message:', response.data);

                    const raw = extractWebhookText(response.data);
                    const replyText = (raw && raw.replace(/\*\*/g, '*').trim()) || 'Estamos experimentando problemas, por favor intente más tarde';
                    await globalSocket.sendMessage(remoteJid, { text: replyText });
                    console.log(`📤 Respuesta enviada a ${remoteJid}`);
                } catch (error) {
                    const status = error.response?.status;
                    const body = error.response?.data || error.message;
                    console.error('❌ Error al procesar mensajes agrupados:', status, body);
                }
            }, DELAY_TIME);
    
            newMessages.push(newMessage);
        }
    });
}

// Inicia la conexión directa a WhatsApp sin servidor HTTP
connectToWhatsApp();