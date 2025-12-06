import { config } from "./config";

export const Api = {

    BASE_API: process.env.NEXT_PUBLIC_BASE_API || 'http://localhost:8083',

    Folder: {
        CREATE_FOLDER: '/api/v1/folders',
        GET_FOLDER: '/api/v1/folders',
        GET_ALL_FOLDERS: '/api/v1/folders',
        UPDATE_PATIENT_PROFILE: '/api/v1/folders/patient-profile',
        RENAME_FOLDER: '/api/v1/folders',
        DELETE_FOLDER: '/api/v1/folders'
    },
    
    ChatSession: {
        CREATE_CHAT_SESSION: '/api/v1/chatsessions/analyze-and-create-chatsession',
        CREATE_TEXT_CHAT_SESSION: '/api/v1/chatsessions/create-text-chatsession',
        GET_CHAT_SESSION: '/api/v1/chatsessions',
        GET_CHAT_SESSIONS_BY_FOLDER: '/api/v1/chatsessions/folder',
        SEND_CHAT_MESSAGE: '/api/v1/chatsessions',
        QUERY_PUBMED_RAG: '/api/v1/chatsessions/query-pubmed-rag',
        RENAME_CHAT_SESSION: '',
        DELETE_CHAT_SESSION: '/api/v1/chatsessions'
    },


    XrayDetection: {
        DETECT_XRAY: config.XRAY_DETECTION_API,
    },

}